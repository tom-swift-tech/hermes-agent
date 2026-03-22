#!/usr/bin/env python3
import json
from pathlib import Path
from datetime import datetime, timezone
import requests

STATE_PATH = Path('/home/tom/.hermes/hermes-agent/dashboards/paper_wallet_state.json')
HTML_PATH = Path('/home/tom/.hermes/hermes-agent/dashboards/paper_wallet_status.html')
MAIN_DASHBOARD_PATH = Path('/home/tom/.hermes/hermes-agent/dashboards/paper_wallet_dashboard.html')

START_BALANCE = 100.0
RISK_PCT = 0.01
MAX_NOTIONAL_PCT = 0.30
STOP_PCT = 0.03
TARGET_PCT = 0.06
MAX_HOLD_HOURS = 48

# 2-regime mode
# Regime 1 (risk-on momentum): full risk
# Regime 2 (risk-off mean-reversion): reduced risk, tighter exits
RISK_ON_MIN_CHG = 1.0
RISK_ON_MIN_FNG = 25
RISK_OFF_MAX_FNG = 25
RISK_OFF_MAX_CHG = -1.0
RISK_OFF_RISK_MULT = 0.6
RISK_OFF_STOP_PCT = 0.02
RISK_OFF_TARGET_PCT = 0.03


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def fetch_market():
    cg = requests.get(
        'https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true',
        timeout=20,
    ).json()
    fg = requests.get('https://api.alternative.me/fng/?limit=1', timeout=20).json()['data'][0]
    return {
        'btc': float(cg['bitcoin']['usd']),
        'eth': float(cg['ethereum']['usd']),
        'btc_chg': float(cg['bitcoin'].get('usd_24h_change', 0.0)),
        'eth_chg': float(cg['ethereum'].get('usd_24h_change', 0.0)),
        'fng': int(fg['value']),
        'fng_class': fg['value_classification'],
    }


def load_state():
    if not STATE_PATH.exists():
        return {
            'start_balance': START_BALANCE,
            'balance': START_BALANCE,
            'equity': START_BALANCE,
            'open_position': None,
            'trades': [],
            'last_update': now_iso(),
            'notes': 'Initialized',
        }
    return json.loads(STATE_PATH.read_text())


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2))


def hours_open(opened_at_iso):
    opened = datetime.fromisoformat(opened_at_iso)
    return (datetime.now(timezone.utc) - opened).total_seconds() / 3600


def maybe_close(state, mkt):
    pos = state.get('open_position')
    if not pos:
        return 'NO_POSITION'

    px = mkt['btc'] if pos['symbol'] == 'BTC' else mkt['eth']
    reason = None
    if px <= pos['stop']:
        reason = 'STOP'
    elif px >= pos['target']:
        reason = 'TARGET'
    elif hours_open(pos['opened_at']) >= MAX_HOLD_HOURS:
        reason = 'TIME_STOP'

    if not reason:
        pnl = (px - pos['entry']) * pos['qty']
        state['equity'] = round(state['balance'] + pnl, 6)
        return 'HOLD'

    pnl = (px - pos['entry']) * pos['qty']
    state['balance'] = round(state['balance'] + pnl, 6)
    state['equity'] = state['balance']
    trade = {
        'id': len(state['trades']) + 1,
        'symbol': pos['symbol'],
        'side': 'LONG',
        'entry': pos['entry'],
        'exit': px,
        'qty': pos['qty'],
        'opened_at': pos['opened_at'],
        'closed_at': now_iso(),
        'reason': reason,
        'regime': pos.get('regime', 'UNKNOWN'),
        'pnl': round(pnl, 6),
        'r_multiple': round(pnl / max(pos['risk_dollar'], 1e-9), 4),
    }
    state['trades'].append(trade)
    state['open_position'] = None
    return f'CLOSE_{reason}'


def maybe_open(state, mkt):
    if state.get('open_position'):
        return 'ALREADY_OPEN'

    regime = None
    stop_pct = STOP_PCT
    target_pct = TARGET_PCT
    risk_mult = 1.0

    # Regime 1: risk-on momentum
    if (mkt['btc_chg'] > RISK_ON_MIN_CHG and mkt['eth_chg'] > RISK_ON_MIN_CHG and mkt['fng'] >= RISK_ON_MIN_FNG):
        regime = 'RISK_ON_MOMO'

    # Regime 2: risk-off mean-reversion (smaller risk, tighter stop/target)
    elif (mkt['btc_chg'] <= RISK_OFF_MAX_CHG and mkt['fng'] <= RISK_OFF_MAX_FNG):
        regime = 'RISK_OFF_MEANREV'
        stop_pct = RISK_OFF_STOP_PCT
        target_pct = RISK_OFF_TARGET_PCT
        risk_mult = RISK_OFF_RISK_MULT

    if regime is None:
        return 'NO_SIGNAL'

    equity = state['equity']
    risk_dollar = equity * RISK_PCT * risk_mult
    notional_by_risk = risk_dollar / stop_pct
    notional_cap = equity * MAX_NOTIONAL_PCT
    notional = min(notional_by_risk, notional_cap)

    entry = mkt['btc']
    qty = notional / entry
    stop = entry * (1 - stop_pct)
    target = entry * (1 + target_pct)

    state['open_position'] = {
        'symbol': 'BTC',
        'entry': round(entry, 6),
        'qty': round(qty, 10),
        'stop': round(stop, 6),
        'target': round(target, 6),
        'risk_dollar': round(risk_dollar, 6),
        'notional': round(notional, 6),
        'regime': regime,
        'opened_at': now_iso(),
    }
    return f'OPEN_LONG_BTC_{regime}'


def compute_metrics(state):
    trades = state['trades']
    wins = [t for t in trades if t['pnl'] > 0]
    losses = [t for t in trades if t['pnl'] < 0]
    gross_win = sum(t['pnl'] for t in wins)
    gross_loss = abs(sum(t['pnl'] for t in losses))
    pf = (gross_win / gross_loss) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)

    eq = state['start_balance']
    peak = eq
    max_dd = 0.0
    for t in trades:
        eq += t['pnl']
        peak = max(peak, eq)
        dd = (peak - eq) / peak if peak > 0 else 0
        max_dd = max(max_dd, dd)

    return {
        'trades': len(trades),
        'win_rate': (len(wins) / len(trades) * 100) if trades else 0.0,
        'profit_factor': pf,
        'max_drawdown_pct': max_dd * 100,
    }


def render_html(state, mkt, action):
    metrics = compute_metrics(state)
    pos = state.get('open_position')
    rows = ''
    for t in reversed(state['trades'][-200:]):
        rows += (
            f"<tr><td>{t['id']}</td><td>{t['symbol']}</td><td>{t.get('regime','N/A')}</td><td>{t['entry']:.2f}</td><td>{t['exit']:.2f}</td>"
            f"<td>{t['qty']:.6f}</td><td>{t['reason']}</td><td>{t['r_multiple']:.2f}R</td><td>{t['pnl']:.2f}</td></tr>"
        )

    pos_block = 'None'
    if pos:
        pos_block = (
            f"BTC LONG [{pos.get('regime','N/A')}] | entry {pos['entry']:.2f} qty {pos['qty']:.6f} | "
            f"stop {pos['stop']:.2f} target {pos['target']:.2f}"
        )

    # Equity series for chart: start -> after each closed trade -> current equity if position open
    eq = [float(state['start_balance'])]
    for t in state['trades']:
        eq.append(eq[-1] + float(t['pnl']))
    if state.get('open_position'):
        eq.append(float(state['equity']))
    eq_json = json.dumps(eq)

    html = f"""<!doctype html>
<html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1.0'>
<meta http-equiv='refresh' content='30'>
<title>Paper Wallet Dashboard</title>
<style>
body{{font-family:Arial;background:#0f172a;color:#e2e8f0;padding:20px;line-height:1.35}}
.card{{background:#1e293b;padding:12px;border-radius:8px;margin:8px 0}}
.grid{{display:grid;grid-template-columns:repeat(2,minmax(240px,1fr));gap:10px}}
table{{width:100%;border-collapse:collapse;background:#111827;border-radius:6px;overflow:hidden}}
td,th{{border-bottom:1px solid #334155;padding:7px;text-align:left;font-size:13px}}
canvas{{width:100%;max-height:260px;background:#111827;border-radius:6px;margin:8px 0}}
small{{opacity:0.8}}
</style></head><body>
<h1>Paper Wallet Dashboard ($100 Start)</h1>
<small>Auto-refreshes every 30 seconds. Generated by paper_wallet_engine.py</small>
<div class='card'>Last update: {now_iso()} | Engine action: {action}</div>
<div class='grid'>
  <div class='card'><b>Balance</b><br>${state['balance']:.2f}</div>
  <div class='card'><b>Equity</b><br>${state['equity']:.2f}</div>
  <div class='card'><b>Open Position</b><br>{pos_block}</div>
  <div class='card'><b>Market Snapshot</b><br>BTC ${mkt['btc']:.2f} ({mkt['btc_chg']:+.2f}%) | ETH ${mkt['eth']:.2f} ({mkt['eth_chg']:+.2f}%) | F&G {mkt['fng']} {mkt['fng_class']}</div>
</div>
<div class='card'>Trades: {metrics['trades']} | Win rate: {metrics['win_rate']:.1f}% | Profit factor: {metrics['profit_factor']:.2f} | Max DD: {metrics['max_drawdown_pct']:.2f}%</div>

<h2>Equity Curve</h2>
<canvas id='equityChart' width='1200' height='260'></canvas>
<script>
(function(){{
  const eq = {eq_json};
  const canvas = document.getElementById('equityChart');
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0,0,canvas.width,canvas.height);
  if (!eq || eq.length < 2) return;

  const min = Math.min.apply(null, eq);
  const max = Math.max.apply(null, eq);
  const pad = 20;
  const h = canvas.height - pad*2;
  const w = canvas.width - pad*2;

  ctx.strokeStyle = '#22c55e';
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (let i=0;i<eq.length;i++){{
    const v = eq[i];
    const x = pad + (i/(eq.length-1))*w;
    const y = pad + (1-((v-min)/(max-min || 1)))*h;
    if (i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
  }}
  ctx.stroke();

  // baseline text
  ctx.fillStyle = '#94a3b8';
  ctx.font = '12px Arial';
  ctx.fillText('Start: $' + eq[0].toFixed(2), pad, 14);
  ctx.fillText('Now: $' + eq[eq.length-1].toFixed(2), pad+140, 14);
}})();
</script>

<h2>Closed Trades</h2>
<table><thead><tr><th>ID</th><th>Sym</th><th>Regime</th><th>Entry</th><th>Exit</th><th>Qty</th><th>Reason</th><th>R</th><th>PnL $</th></tr></thead>
<tbody>{rows}</tbody></table>
</body></html>"""
    HTML_PATH.parent.mkdir(parents=True, exist_ok=True)
    HTML_PATH.write_text(html)
    MAIN_DASHBOARD_PATH.write_text(html)


def main():
    state = load_state()
    mkt = fetch_market()

    close_action = maybe_close(state, mkt)
    open_action = maybe_open(state, mkt)
    action = f"{close_action} | {open_action}"

    state['last_update'] = now_iso()
    state['notes'] = action

    save_state(state)
    render_html(state, mkt, action)

    print(json.dumps({
        'action': action,
        'balance': state['balance'],
        'equity': state['equity'],
        'open_position': state['open_position'] is not None,
        'trades': len(state['trades'])
    }))


if __name__ == '__main__':
    main()
