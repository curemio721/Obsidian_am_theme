#!/usr/bin/env python3
"""
Render a Game Boy Color (Pokemon Gold & Silver style) 2D Fog-of-War Knowledge Map
from a canonical roadmap.json file into a single self-contained interactive HTML.

Usage:
  python3 render_world_map.py <roadmap.json> <output.html> [extra_output.html ...]
"""

import json
import sys
from pathlib import Path

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__PAGE_TITLE__</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Press+Start+2P&family=Silkscreen:wght@400;700&display=swap" rel="stylesheet" />
<style>
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background: var(--background, #141824);
    color: var(--foreground, #f4f4ec);
    font-family: var(--font-sans, -apple-system, BlinkMacSystemFont, "PingFang SC", "Helvetica Neue", sans-serif);
    -webkit-font-smoothing: antialiased;
  }

  .gbc-shell {
    --gbc-cream: #f8f6e8;
    --gbc-cream-dim: #e8e2c8;
    --gbc-ink: #182028;
    --gbc-ink-soft: #485260;
    --gbc-gold: #f8c830;
    --gbc-gold-dark: #b87810;
    --gbc-blue: #3068c8;
    --gbc-green: #389840;
    --gbc-red: #d84038;
    --gbc-bezel: #202838;
    --gbc-bezel-hi: #344058;
    --gbc-bezel-lo: #101520;
    --px-font: "Press Start 2P", "Silkscreen", ui-monospace, SFMono-Regular, Menlo, monospace;

    width: 100%;
    background: var(--gbc-bezel);
    border: 2px solid var(--gbc-bezel-hi);
    border-radius: var(--radius, 10px);
    padding: 12px;
    color: var(--gbc-cream);
    box-shadow: inset 0 2px 0 rgba(255,255,255,0.08), inset 0 -3px 0 rgba(0,0,0,0.45);
    user-select: none;
  }

  /* Top Pokegear HUD */
  .pokegear-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 8px 10px;
    margin-bottom: 10px;
    background: #141b29;
    border: 2px solid #3c4b68;
    box-shadow: inset 0 0 0 2px #0b0f18;
    border-radius: 6px;
  }

  .brand-group {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }

  .gbc-led {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #ff4838;
    box-shadow: 0 0 8px #ff5848, inset -2px -2px 0 #a01810;
    flex-shrink: 0;
  }

  .brand-title {
    font-family: var(--px-font);
    font-size: 11px;
    letter-spacing: 0.5px;
    color: var(--gbc-gold);
    text-shadow: 2px 2px 0 #101420;
    line-height: 1.3;
  }

  .brand-sub {
    font-size: 11px;
    color: #9aa8c4;
    margin-top: 2px;
  }

  .hud-stats {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }

  .stat-chip {
    font-family: var(--px-font);
    font-size: 9px;
    padding: 5px 8px;
    border-radius: 4px;
    background: #1c2538;
    border: 1px solid #3a4a68;
    color: #e6ecf8;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    white-space: nowrap;
  }

  .stat-chip.gold { border-color: #9c7420; color: #ffe070; background: #2c2414; }
  .stat-chip.quest { border-color: #2e849c; color: #78e8ff; background: #142834; }
  .stat-chip.green { border-color: #367844; color: #88f098; background: #162a1e; }

  .hud-controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 5px;
  }

  .gbc-btn {
    font-family: var(--px-font);
    font-size: 8.5px;
    line-height: 1;
    padding: 6px 8px;
    border-radius: 4px;
    border: 2px solid #485878;
    background: #222e46;
    color: #e8eef8;
    cursor: pointer;
    transition: transform 0.06s ease, background 0.12s ease, border-color 0.12s ease;
    white-space: nowrap;
  }
  .gbc-btn:hover { background: #2e3e5e; border-color: #7890b8; }
  .gbc-btn:active { transform: translateY(1px); }
  .gbc-btn.active {
    background: #3a5488;
    border-color: var(--gbc-gold);
    color: #fff2a8;
  }
  .gbc-btn.warn {
    background: #482428;
    border-color: #a84848;
    color: #ffd0c8;
  }
  .gbc-btn.hidden { display: none; }

  /* Screen Bezel + Pixel Canvas */
  .screen-frame {
    position: relative;
    background: #0d121c;
    border: 3px solid #101520;
    box-shadow: 0 0 0 2px #3c4a66, inset 0 0 18px rgba(0,0,0,0.65);
    border-radius: 6px;
    overflow: hidden;
  }

  canvas#worldCanvas {
    display: block;
    width: 100%;
    height: auto;
    aspect-ratio: 16 / 10;
    image-rendering: pixelated;
    image-rendering: crisp-edges;
    cursor: pointer;
    background: #141c30;
  }

  .screen-overlay-legend {
    position: absolute;
    left: 8px;
    top: 8px;
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    pointer-events: none;
  }

  .legend-pill {
    font-family: var(--px-font);
    font-size: 7.5px;
    padding: 3px 6px;
    background: rgba(16, 22, 36, 0.84);
    border: 1px solid rgba(255, 255, 255, 0.22);
    border-radius: 3px;
    color: #e8eef8;
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .dot {
    width: 7px;
    height: 7px;
    display: inline-block;
    border: 1px solid #000;
  }
  .dot.explored { background: #68d858; }
  .dot.mastered { background: #f8d030; }
  .dot.frontier { background: #58e8ff; }
  .dot.fog { background: #2c385c; }

  .key-hint {
    position: absolute;
    right: 8px;
    top: 8px;
    font-family: var(--px-font);
    font-size: 7.5px;
    padding: 3px 6px;
    background: rgba(16, 22, 36, 0.84);
    border: 1px solid rgba(255, 255, 255, 0.2);
    border-radius: 3px;
    color: #c8d4ec;
    pointer-events: none;
  }

  .toast-banner {
    position: absolute;
    left: 50%;
    bottom: 10px;
    transform: translateX(-50%) translateY(8px);
    opacity: 0;
    pointer-events: none;
    background: #182030;
    border: 2px solid var(--gbc-gold);
    color: #fff6c8;
    font-family: var(--px-font);
    font-size: 9px;
    padding: 7px 12px;
    border-radius: 4px;
    box-shadow: 0 4px 14px rgba(0,0,0,0.55);
    transition: opacity 0.18s ease, transform 0.18s ease;
    white-space: nowrap;
    max-width: 92%;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .toast-banner.show {
    opacity: 1;
    transform: translateX(-50%) translateY(0);
  }

  /* Classic Pokemon Gold/Silver Double-Border Dialogue Box */
  .dialogue-panel {
    margin-top: 10px;
    background: var(--gbc-cream);
    color: var(--gbc-ink);
    border: 3px solid var(--gbc-ink);
    box-shadow:
      inset 0 0 0 2px var(--gbc-cream),
      inset 0 0 0 4px var(--gbc-ink),
      0 2px 0 rgba(0,0,0,0.4);
    border-radius: 6px;
    padding: 13px 15px;
    display: grid;
    grid-template-columns: minmax(0, 1fr) 215px;
    gap: 14px;
    align-items: start;
  }

  @media (max-width: 680px) {
    .dialogue-panel {
      grid-template-columns: 1fr;
    }
  }

  .dlg-header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-bottom: 6px;
  }

  .dlg-town {
    font-family: var(--px-font);
    font-size: 11px;
    color: var(--gbc-ink);
    line-height: 1.35;
  }

  .dlg-status {
    font-family: var(--px-font);
    font-size: 8px;
    padding: 3px 7px;
    border-radius: 3px;
    border: 2px solid var(--gbc-ink);
    text-transform: uppercase;
  }
  .dlg-status.explored { background: #c8f0b8; color: #144818; }
  .dlg-status.mastered { background: #ffe468; color: #5c3800; }
  .dlg-status.frontier { background: #b8f0ff; color: #0c445c; }
  .dlg-status.fog { background: #c8cde0; color: #283048; }

  .dlg-topic {
    font-size: 13.5px;
    font-weight: 700;
    color: #1c2d48;
    margin-bottom: 4px;
  }

  .dlg-source {
    font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace);
    font-size: 11px;
    color: #546278;
    margin-bottom: 7px;
    word-break: break-word;
  }

  .dlg-summary {
    font-size: 12.5px;
    line-height: 1.55;
    color: #202834;
    user-select: text;
  }

  .dlg-prereq {
    margin-top: 7px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 5px;
    font-size: 11.5px;
    color: #384458;
  }

  .prereq-chip {
    font-family: var(--px-font);
    font-size: 8px;
    padding: 3px 6px;
    border: 1.5px solid #283850;
    background: #e6ecfa;
    color: #1c3460;
    border-radius: 3px;
    cursor: pointer;
  }
  .prereq-chip:hover { background: #d0defa; }

  /* Battle-Menu Action Box */
  .action-box {
    background: #fffdf5;
    border: 2px solid var(--gbc-ink);
    border-radius: 4px;
    padding: 7px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .action-title {
    font-family: var(--px-font);
    font-size: 8px;
    color: #606878;
    padding: 0 4px 4px;
    border-bottom: 1px dashed #b8b4a0;
  }

  .menu-cmd {
    display: flex;
    align-items: center;
    gap: 6px;
    width: 100%;
    text-align: left;
    padding: 7px 8px;
    font-family: var(--px-font);
    font-size: 8.5px;
    line-height: 1.35;
    background: transparent;
    color: var(--gbc-ink);
    border: 1.5px solid transparent;
    border-radius: 3px;
    cursor: pointer;
    text-decoration: none;
  }
  .menu-cmd::before {
    content: "▶";
    opacity: 0.25;
    font-size: 9px;
    flex-shrink: 0;
  }
  .menu-cmd:hover, .menu-cmd:focus-visible {
    background: #efe8cc;
    border-color: var(--gbc-ink);
    outline: none;
  }
  .menu-cmd:hover::before, .menu-cmd:focus-visible::before {
    opacity: 1;
    color: var(--gbc-red);
  }
  .menu-cmd.primary {
    background: #fff2bd;
    border-color: #c89420;
  }
  .menu-cmd.primary:hover {
    background: #ffe688;
    border-color: var(--gbc-ink);
  }
  .menu-cmd.quest {
    background: #daf6ff;
    border-color: #2e86a8;
  }
  .menu-cmd.quest:hover {
    background: #b8ecff;
    border-color: var(--gbc-ink);
  }

  /* Gym Badge Case Strip */
  .badge-case {
    margin-top: 10px;
    background: #141b29;
    border: 2px solid #3c4b68;
    box-shadow: inset 0 0 0 2px #0b0f18;
    border-radius: 6px;
    padding: 8px 10px;
  }

  .badge-case-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 7px;
  }

  .badge-case-title {
    font-family: var(--px-font);
    font-size: 9px;
    color: var(--gbc-gold);
  }

  .badge-case-hint {
    font-size: 11px;
    color: #96a4be;
  }

  .badge-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(86px, 1fr));
    gap: 6px;
  }

  .badge-slot {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 5px 6px;
    border-radius: 4px;
    background: #1a2234;
    border: 1.5px solid #2c3850;
    cursor: pointer;
    transition: border-color 0.12s ease, background 0.12s ease;
    text-align: left;
  }
  .badge-slot:hover {
    border-color: #6c84b0;
    background: #222d44;
  }
  .badge-slot.selected {
    border-color: #88d8ff;
  }
  .badge-slot.earned {
    background: #2b2412;
    border-color: #e0b028;
    box-shadow: inset 0 0 8px rgba(248, 200, 48, 0.18);
  }

  .badge-slot canvas {
    width: 18px;
    height: 18px;
    image-rendering: pixelated;
    flex-shrink: 0;
  }

  .badge-slot-label {
    font-family: var(--px-font);
    font-size: 7px;
    line-height: 1.3;
    color: #7d8ba8;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .badge-slot.earned .badge-slot-label {
    color: #ffe888;
  }
</style>
</head>
<body>
<div class="gbc-shell" id="gbcShell">
  <div class="pokegear-bar">
    <div class="brand-group">
      <span class="gbc-led" title="GBC Power"></span>
      <div>
        <div class="brand-title" id="worldTitle">LLM JOHTO · POKÉGEAR MAP</div>
        <div class="brand-sub" id="worldSubtitle">From Zero to Modern LLMs · Fog of War</div>
      </div>
    </div>

    <div class="hud-stats">
      <span class="stat-chip green" id="statExplored">MAP 10/22</span>
      <span class="stat-chip gold" id="statBadges">BADGES 0/10</span>
      <span class="stat-chip quest" id="statQuests">QUESTS 7</span>
    </div>

    <div class="hud-controls">
      <button class="gbc-btn active" id="btnTime" title="Pokemon Gold/Silver Time of Day">☀ DAY</button>
      <button class="gbc-btn" id="btnScan" title="Peek Deep Fog raw/ chapters">👁 SCAN FOG</button>
      <button class="gbc-btn" id="btnSfx" title="8-bit Game Boy Color sound effects">🔇 SFX</button>
      <button class="gbc-btn hidden" id="btnExport" title="Copy updated roadmap.json">💾 JSON</button>
      <button class="gbc-btn warn hidden" id="btnReset" title="Reset preview toggles back to roadmap.json">↺ RESET</button>
    </div>
  </div>

  <div class="screen-frame">
    <canvas id="worldCanvas" width="512" height="320" tabindex="0" aria-label="LLM Johto 2D Fog of War Map"></canvas>
    <div class="screen-overlay-legend">
      <span class="legend-pill"><span class="dot explored"></span>EXPLORED</span>
      <span class="legend-pill"><span class="dot mastered"></span>BADGE</span>
      <span class="legend-pill"><span class="dot frontier"></span>QUEST</span>
      <span class="legend-pill"><span class="dot fog"></span>FOG</span>
    </div>
    <div class="key-hint">CLICK / WASD · TAB: QUESTS</div>
    <div class="toast-banner" id="toastBanner">Copied!</div>
  </div>

  <div class="dialogue-panel">
    <div class="dlg-info">
      <div class="dlg-header">
        <span class="dlg-town" id="dlgTown">SILICON FORGE</span>
        <span class="dlg-status explored" id="dlgStatus">EXPLORED</span>
      </div>
      <div class="dlg-topic" id="dlgTopic">Step 8 · 6ND FLOPs, Precision & Roofline</div>
      <div class="dlg-source" id="dlgSource">From-Zero §Step 8 · CS336 Lec 2 & Assign 1</div>
      <div class="dlg-summary" id="dlgSummary"></div>
      <div class="dlg-prereq" id="dlgPrereq"></div>
    </div>

    <div class="action-box">
      <div class="action-title">POKÉGEAR COMMANDS</div>
      <div id="actionButtons"></div>
    </div>
  </div>

  <div class="badge-case">
    <div class="badge-case-header">
      <span class="badge-case-title">JOHTO GYM BADGE CASE (SOCRATIC / FEYNMAN MASTERY)</span>
      <span class="badge-case-hint">点击徽章可瞬移至对应道馆 · 击败拷打测试后点亮金章</span>
    </div>
    <div class="badge-grid" id="badgeGrid"></div>
  </div>
</div>

<script>
/*__ROADMAP_JSON_START__*/
const INITIAL_ROADMAP = __ROADMAP_JSON__;
/*__ROADMAP_JSON_END__*/

(() => {
  // Deep copy working state so user can experiment with Simulate Clear / Toggle Badge & Reset cleanly
  const DATA = JSON.parse(JSON.stringify(INITIAL_ROADMAP));
  const BASE_STATUS = {};
  for (const n of DATA.nodes) BASE_STATUS[n.id] = n.status;

  const COLS = DATA.grid.cols || 32;
  const ROWS = DATA.grid.rows || 20;
  const TILE = DATA.grid.tileSize || 16;
  const W = COLS * TILE;
  const H = ROWS * TILE;

  const canvas = document.getElementById('worldCanvas');
  const ctx = canvas.getContext('2d');
  ctx.imageSmoothingEnabled = false;

  // State
  const nodeById = {};
  const adj = {};
  for (const n of DATA.nodes) {
    nodeById[n.id] = n;
    adj[n.id] = [];
  }
  for (const e of DATA.edges) {
    if (adj[e.from] && adj[e.to]) {
      adj[e.from].push({ to: e.to, kind: e.kind });
      adj[e.to].push({ to: e.from, kind: e.kind });
    }
  }

  let selectedId = 'step8-hardware';
  let hoveredId = null;
  let scanFog = false;
  let sfxEnabled = false;
  let timeModes = ['day', 'dusk', 'nite'];
  let timeIdx = 0; // default DAY for crisp Gen 2 colors
  let dirtyPreview = false;

  // Trainer (Gold/Ethan) animation state — stand right beside the landmark doorway so sprites stay clear
  const startNode = nodeById[selectedId] || DATA.nodes[0];
  const trainer = {
    x: startNode.x * TILE + 14,
    y: startNode.y * TILE + 13,
    dir: 'down',
    path: [],
    moving: false,
    stepFrame: 0,
    speed: 1.75
  };

  // Particle effects (Golden Badge burst & quest sparkles)
  const particles = [];

  // Optional 8-bit WebAudio GBC Chiptune Synth (no external media)
  let audioCtx = null;
  function playTone(freqs, dur = 0.06, type = 'square', vol = 0.045) {
    if (!sfxEnabled) return;
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      if (!audioCtx) audioCtx = new AC();
      if (audioCtx.state === 'suspended') audioCtx.resume();
      const now = audioCtx.currentTime;
      freqs.forEach((f, idx) => {
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(f, now + idx * dur);
        gain.gain.setValueAtTime(vol, now + idx * dur);
        gain.gain.exponentialRampToValueAtTime(0.001, now + (idx + 1) * dur);
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start(now + idx * dur);
        osc.stop(now + (idx + 1) * dur + 0.01);
      });
    } catch (_) {}
  }

  function sfxSelect() { playTone([660, 880], 0.045, 'square', 0.035); }
  function sfxStep() { playTone([220], 0.025, 'triangle', 0.02); }
  function sfxBadge() { playTone([523.25, 659.25, 783.99, 1046.5, 1318.5], 0.075, 'square', 0.045); }
  function sfxReveal() { playTone([440, 554.37, 659.25, 880], 0.065, 'triangle', 0.045); }

  // Deterministic hash for terrain detailing
  function hash2(x, y) {
    let n = (x * 374761393 + y * 668265263) ^ 0x5bf03635;
    n = (n ^ (n >> 13)) * 1274126177;
    return ((n ^ (n >> 16)) >>> 0) / 4294967295;
  }

  // Compute effective display status: explored / mastered / frontier / fog
  function isLit(n) {
    return n.status === 'explored' || n.status === 'mastered';
  }

  function getEffectiveStatus(n) {
    if (n.status === 'mastered') return 'mastered';
    if (n.status === 'explored') return 'explored';
    // Fog node: if any neighbor is explored/mastered -> FRONTIER QUEST!
    const neighbors = adj[n.id] || [];
    for (const nb of neighbors) {
      if (isLit(nodeById[nb.to])) return 'frontier';
    }
    return 'fog';
  }

  // Build logical terrain tile grid (32 x 20)
  // Tile types: 'grass', 'water', 'sand', 'mountain', 'snow', 'tree', 'ruin_ground', 'road', 'bridge'
  const terrain = Array.from({ length: ROWS }, () => Array(COLS).fill('grass'));

  function buildTerrain() {
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        // Southwest Johto Ocean & Southern Bay
        if ((r >= 17 && c <= 14) || (r >= 15 && c <= 3) || (c <= 1 && r >= 12) || (r === 19 && c <= 22)) {
          terrain[r][c] = 'water';
        }
        // Metrics Isle landmass around (2, 18)
        if (Math.hypot(c - 2, r - 18) <= 1.55) {
          terrain[r][c] = 'sand';
        }
        // Scenic Johto River curving from north (col 18) down to bay
        const riverCol = Math.round(18 + Math.sin(r * 0.35) * 1.15);
        if (r >= 0 && r <= 19 && c === riverCol && r !== 7 && r !== 11 && r !== 14) {
          // Keep narrow river channel
          terrain[r][c] = 'water';
        }
        if (r >= 0 && r <= 19 && c === riverCol && (r === 7 || r === 11 || r === 14)) {
          terrain[r][c] = 'water';
        }

        // Eastern Mt. Silver Highlands & Snowy Summit
        if (c >= 25 && r <= 15) {
          terrain[r][c] = 'mountain';
        }
        if ((c >= 26 && r <= 7) || (c >= 24 && r <= 3)) {
          terrain[r][c] = 'snow';
        }
        if (c >= 28 && r >= 11 && r <= 16) {
          terrain[r][c] = 'mountain';
        }

        // Northern Ancient Plateau around Ruins & Twin Shrine
        if (r <= 4 && c >= 4 && c <= 15) {
          terrain[r][c] = 'ruin_ground';
        }
      }
    }

    // Coastal sand border where grass meets southwest ocean
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        if (terrain[r][c] === 'grass') {
          let nearOcean = false;
          for (const [dr, dc] of [[1,0],[-1,0],[0,1],[0,-1]]) {
            const nr = r + dr, nc = c + dc;
            if (nr >= 0 && nr < ROWS && nc >= 0 && nc < COLS && terrain[nr][nc] === 'water' && nc <= 15 && nr >= 14) {
              nearOcean = true;
            }
          }
          if (nearOcean) terrain[r][c] = 'sand';
        }
      }
    }

    // Ensure every node stands on solid ground (except harbor sits on sand/grass edge)
    for (const n of DATA.nodes) {
      if (terrain[n.y][n.x] === 'water') {
        terrain[n.y][n.x] = (n.id === 'foundations-eval') ? 'sand' : 'grass';
      }
    }

    // Carve Manhattan / L-shaped RPG dirt routes & wooden bridges along edges
    const routeSet = new Set();
    for (const e of DATA.edges) {
      const a = nodeById[e.from];
      const b = nodeById[e.to];
      let cx = a.x, cy = a.y;
      // Prefer horizontal then vertical (or vice versa for clean look)
      const horizFirst = ((a.x + b.y) % 2 === 0);
      if (horizFirst) {
        while (cx !== b.x) {
          routeSet.add(`${cx},${cy}`);
          cx += Math.sign(b.x - cx);
        }
        while (cy !== b.y) {
          routeSet.add(`${cx},${cy}`);
          cy += Math.sign(b.y - cy);
        }
      } else {
        while (cy !== b.y) {
          routeSet.add(`${cx},${cy}`);
          cy += Math.sign(b.y - cy);
        }
        while (cx !== b.x) {
          routeSet.add(`${cx},${cy}`);
          cx += Math.sign(b.x - cx);
        }
      }
      routeSet.add(`${b.x},${b.y}`);
    }

    // Apply roads & bridges
    for (const key of routeSet) {
      const [c, r] = key.split(',').map(Number);
      if (terrain[r][c] === 'water') {
        terrain[r][c] = 'bridge';
      } else if (terrain[r][c] === 'grass' || terrain[r][c] === 'sand' || terrain[r][c] === 'ruin_ground') {
        terrain[r][c] = 'road';
      }
    }

    // Place scenic GBC Johto Pine/Oak Tree groves on unused border & meadow tiles
    const nodeBlocked = new Set();
    for (const n of DATA.nodes) {
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          nodeBlocked.add(`${n.x + dx},${n.y + dy}`);
        }
      }
    }

    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        if (terrain[r][c] !== 'grass') continue;
        if (nodeBlocked.has(`${c},${r}`)) continue;
        // Dense border forests on top/left edges & scattered groves
        const isEdge = (r === 0 || c === 0 || c === COLS - 1 || r === ROWS - 1);
        const h = hash2(c, r);
        if (isEdge || h > 0.77) {
          terrain[r][c] = 'tree';
        }
      }
    }
  }
  buildTerrain();

  // Compute tile-level route paths for each edge so trainer & glowing trails follow exact roads
  function getEdgeTilePath(a, b) {
    const pts = [];
    let cx = a.x, cy = a.y;
    const horizFirst = ((a.x + b.y) % 2 === 0);
    if (horizFirst) {
      while (cx !== b.x) { pts.push([cx, cy]); cx += Math.sign(b.x - cx); }
      while (cy !== b.y) { pts.push([cx, cy]); cy += Math.sign(b.y - cy); }
    } else {
      while (cy !== b.y) { pts.push([cx, cy]); cy += Math.sign(b.y - cy); }
      while (cx !== b.x) { pts.push([cx, cy]); cx += Math.sign(b.x - cx); }
    }
    pts.push([b.x, b.y]);
    return pts;
  }

  // BFS shortest graph path between two nodes (allowing walking into explored/mastered/frontier)
  function findNodePath(fromId, toId) {
    if (fromId === toId) return [fromId];
    const q = [[fromId]];
    const vis = new Set([fromId]);
    while (q.length) {
      const p = q.shift();
      const cur = p[p.length - 1];
      for (const nb of adj[cur] || []) {
        if (vis.has(nb.to)) continue;
        const nextP = [...p, nb.to];
        if (nb.to === toId) return nextP;
        const st = getEffectiveStatus(nodeById[nb.to]);
        if (st !== 'fog' || scanFog) {
          vis.add(nb.to);
          q.push(nextP);
        }
      }
    }
    return [fromId, toId];
  }

  function walkTrainerTo(targetId) {
    // Find closest node to trainer's current position
    let closest = DATA.nodes[0];
    let bestD = Infinity;
    for (const n of DATA.nodes) {
      const d = Math.hypot(trainer.x - (n.x * TILE + 8), trainer.y - (n.y * TILE + 12));
      if (d < bestD) { bestD = d; closest = n; }
    }
    const nodeSeq = findNodePath(closest.id, targetId);
    const waypoints = [];
    for (let i = 0; i < nodeSeq.length - 1; i++) {
      const a = nodeById[nodeSeq[i]];
      const b = nodeById[nodeSeq[i + 1]];
      const tilePts = getEdgeTilePath(a, b);
      for (let j = (i === 0 ? 0 : 1); j < tilePts.length; j++) {
        const isLast = (i === nodeSeq.length - 2 && j === tilePts.length - 1);
        waypoints.push({
          x: tilePts[j][0] * TILE + (isLast ? 14 : 8),
          y: tilePts[j][1] * TILE + (isLast ? 13 : 11)
        });
      }
    }
    if (waypoints.length === 0) {
      const t = nodeById[targetId];
      waypoints.push({ x: t.x * TILE + 14, y: t.y * TILE + 13 });
    }
    trainer.path = waypoints;
    trainer.moving = true;
  }

  // =========================================================================
  // PIXEL-ART SPRITE ATLAS (100% authentic GBC 16x16 pixel grids!)
  // =========================================================================
  function makeSprite(grid, pal, scale = 1) {
    const h = grid.length;
    const w = grid[0].length;
    const c = document.createElement('canvas');
    c.width = w * scale;
    c.height = h * scale;
    const g = c.getContext('2d');
    g.imageSmoothingEnabled = false;
    for (let y = 0; y < h; y++) {
      const row = grid[y];
      for (let x = 0; x < w; x++) {
        const ch = row[x];
        if (ch === '.' || !pal[ch]) continue;
        g.fillStyle = pal[ch];
        g.fillRect(x * scale, y * scale, scale, scale);
      }
    }
    return c;
  }

  // Classic GBC Pine/Oak Tree (16x16)
  const TREE_SPRITE = makeSprite([
    '....kkkkkkkk....',
    '..kkLLLLLLLLkk..',
    '.kLLGGGGGGGGLLk.',
    '.kLGGGGGGGGGGDk.',
    'kLGGLLGGGGGGDDDk',
    'kLGLLLLGGGGDDDDk',
    'kGGGGGGGGGGDDDDk',
    'kGGDDDDGGDDDDDDk',
    '.kDDDDDDDDDDDDk.',
    '.kkDDTTTTTTDDkk.',
    '..kDDTTBBTTDDk..',
    '...kkTTBBTTkk...',
    '.....kTBBTk.....',
    '.....kTBBTk.....',
    '....kkBBBBkk....',
    '....ssssssss....'
  ], {
    k: '#102818', L: '#80d050', G: '#489838', D: '#246028',
    T: '#905828', B: '#603818', s: 'rgba(16,32,20,0.45)'
  });

  // Landmark 16x16 sprites (day & lit-window night versions)
  const LANDMARK_GRIDS = {
    lab: [
      '....kkkkkkkk....',
      '..kkRRRRRRRRkk..',
      '.kRRrrrrrrrrRRk.',
      'kRRRRCCCRRRRRRRk',
      'kRRRRCCCRRRRRRRk',
      'kkkkkkkkkkkkkkkk',
      '.kWWWWWWWWWWWWk.',
      '.kWWYYWWWWYYWWk.',
      '.kWWYYWWWWYYWWk.',
      '.kWWWWddddWWWWk.',
      '.kWWWWdDDdWWWWk.',
      '.kWWWWdDDdWWWWk.',
      '.kSSSSdDDdSSSSk.',
      '.kkkkkkkkkkkkkk.',
      '..ssssssssssss..',
      '................'
    ],
    town: [
      '.....kkkkkk.....',
      '...kkRRRRRRkk...',
      '..kRRrrrrrrRRk..',
      '.kRRRRRRRRRRRRk.',
      'kRRRRRRRRRRRRRRk',
      'kkkkkkkkkkkkkkkk',
      '.kWWWWWWWWWWWWk.',
      '.kWWYYWWWWWYYWk.',
      '.kWWYYWWWWWYYWk.',
      '.kWWWWWWddWWWWk.',
      '.kWWSSWWdDWWWWk.',
      '.kSSSSWWdDSSSSk.',
      '.kkkkkkkkkkkkkk.',
      '..ssssssssssss..',
      '................',
      '................'
    ],
    tower: [
      '.......AA.......',
      '.......kk.......',
      '......kCCk......',
      '.....kCCCCk.....',
      '......kGGk......',
      '.....kGGGGk.....',
      '.....kGYYGk.....',
      '....kGGGGGGk....',
      '....kGGCCGGk....',
      '...kGGGGGGGGk...',
      '...kGGYYYYGGk...',
      '..kGGGGddGGGGk..',
      '..kSSSSdDSSSSk..',
      '..kkkkkkkkkkkk..',
      '...ssssssssss...',
      '................'
    ],
    clocktower: [
      '.......kk.......',
      '.....kkBBkk.....',
      '...kkBBBBBBkk...',
      '..kBBbbbbbbBBk..',
      '...kkBBBBBBkk...',
      '....kWWWWWWk....',
      '....kWYYYYWk....',
      '....kWYkkYWk....',
      '....kWYYYYWk....',
      '...kWWWWWWWWk...',
      '...kWWddddWWk...',
      '...kSSdDDdSSk...',
      '...kkkkkkkkkk...',
      '....ssssssss....',
      '................',
      '................'
    ],
    dojo: [
      '..kk........kk..',
      '.kRRkkkkkkkkRRk.',
      'kRRRRRRRRRRRRRRk',
      '.kkRRrrrrrrRRkk.',
      '..kkkkkkkkkkkk..',
      '..kWWWWWWWWWWk..',
      '..kWYYWWWWYYWk..',
      '..kWWWWddWWWWk..',
      '..kWWWdDDdWWWk..',
      '..kWWWdDDdWWWk..',
      '..kSSSdDDdSSSk..',
      '..kkkkkkkkkkkk..',
      '...ssssssssss...',
      '................',
      '................',
      '................'
    ],
    pagoda: [
      '.......YY.......',
      '.....kkYYkk.....',
      '...kkYYYYYYkk...',
      '..kRRRRRRRRRRk..',
      '....kWWWWWWk....',
      '..kkYYYYYYYYkk..',
      '.kRRRRRRRRRRRRk.',
      '...kWWYYYYWWk...',
      '.kkYYYYYYYYYYkk.',
      'kRRRRRRRRRRRRRRk',
      '..kWWWddddWWWk..',
      '..kSSSdDDdSSSk..',
      '..kkkkkkkkkkkk..',
      '...ssssssssss...',
      '................',
      '................'
    ],
    lighthouse: [
      '.....kkYYkk.....',
      '....kYYYYYYk....',
      '....kYCCCCYk....',
      '....kkkkkkkk....',
      '.....kRRRRk.....',
      '.....kWWWWk.....',
      '.....kRRRRk.....',
      '....kWWWWWWk....',
      '....kRRRRRRk....',
      '....kWWYYWWk....',
      '...kWWWWWWWWk...',
      '...kRRRddRRRk...',
      '...kSSSdDSSSk...',
      '...kkkkkkkkkk...',
      '....ssssssss....',
      '................'
    ],
    station: [
      '....kkkkkkkk....',
      '..kkBBBBBBBBkk..',
      '.kBBbbbbbbbbBBk.',
      'kBBCCCCCCCCCCBBk',
      'kBBBBBBBBBBBBBBk',
      'kkkkkkkkkkkkkkkk',
      'kWWWWWWWWWWWWWWk',
      'kWWYYYYWWYYYYWWk',
      'kWWYYYYWWYYYYWWk',
      'kCCCCCddddCCCCCk',
      'kSSSSSdDDdSSSSSk',
      'kkkkkkkkkkkkkkkk',
      '.ssssssssssssss.',
      '................',
      '................',
      '................'
    ],
    forge: [
      '..kk............',
      '..kGk..kkkkkk...',
      '..kGk.kRRRRRRk..',
      '..kGkkRRRRRRRRk.',
      '..kGGkRRRRRRRRk.',
      '.kkkkkkkkkkkkkk.',
      '.kGGGGGGGGGGGGk.',
      '.kGGYYGGGGYYGGk.',
      '.kGGYYGGGGYYGGk.',
      '.kGGGGddddGGGGk.',
      '.kGGGGdAAdGGGGk.',
      '.kSSSSdAAdSSSSk.',
      '.kkkkkkkkkkkkkk.',
      '..ssssssssssss..',
      '................',
      '................'
    ],
    ruins: [
      '..kkkkkkkkkkkk..',
      '.kSSSSSSSSSSSSk.',
      '..kSSkSSSSkSSk..',
      '..kSSkCCCCkSSk..',
      '..kSSkCSSCkSSk..',
      '..kSSkCCCCkSSk..',
      '..kSSkSSSSkSSk..',
      '..kSSk....kSSk..',
      '..kSSk.dd.kSSk..',
      '..kSSk.dd.kSSk..',
      '.kSSSSddddSSSSk.',
      '.kkkkkkkkkkkkkk.',
      '..ssssssssssss..',
      '................',
      '................',
      '................'
    ],
    shrine: [
      '.kkkkkkkkkkkkkk.',
      'kRRRRRRRRRRRRRRk',
      '..kkRRkkkkRRkk..',
      '....kRk..kRk....',
      '..kkRRRRRRRRkk..',
      '....kRkCCkRk....',
      '....kRkYYkRk....',
      '....kRk..kRk....',
      '...kSSk..kSSk...',
      '...kSSkddkSSk...',
      '..kSSSSddSSSSk..',
      '..kkkkkkkkkkkk..',
      '...ssssssssss...',
      '................',
      '................',
      '................'
    ],
    harbor: [
      '.........k......',
      '........kWk.....',
      '.......kWWk.....',
      '......kWWWk.....',
      '.....kkkkkk.....',
      '..kkRRRRRRkk....',
      '.kWWWWWWWWWWk...',
      '.kWWYYWWddWWk...',
      '.kSSSSSSSSSSk...',
      'kkkkkkkkkkkkkkkk',
      'kDDDDDDDDDDDDDDk',
      'kddDDddDDddDDddk',
      'kkkkkkkkkkkkkkkk',
      '................',
      '................',
      '................'
    ],
    arena: [
      '....kkkkkkkk....',
      '..kkRRYYYYRRkk..',
      '.kRRRRYYYYRRRRk.',
      'kRRRRRYYYYRRRRRk',
      'kRRRRRRRRRRRRRRk',
      'kkkkkkkkkkkkkkkk',
      '.kWWWWWWWWWWWWk.',
      '.kWWCCWWWWCCWWk.',
      '.kWWCCWddWCCWWk.',
      '.kWWWWdDDdWWWWk.',
      '.kSSSSdDDdSSSSk.',
      '.kkkkkkkkkkkkkk.',
      '..ssssssssssss..',
      '................',
      '................',
      '................'
    ],
    gate: [
      '.kkkk......kkkk.',
      'kYYYYkkkkkkYYYYk',
      'kRRRRRRRRRRRRRRk',
      'kGGGGGGGGGGGGGGk',
      'kGGYYGGGGGGYYGGk',
      'kGGGGkkkkkkGGGGk',
      'kGGGGkddddkGGGGk',
      'kGGGGkddddkGGGGk',
      'kGGGGkddddkGGGGk',
      'kGGGGkddddkGGGGk',
      'kSSSSkddddkSSSSk',
      'kkkkkkkkkkkkkkkk',
      '.ssssssssssssss.',
      '................',
      '................',
      '................'
    ],
    summit: [
      '.......YY.......',
      '.......kY.......',
      '......kk........',
      '.....kWWk.......',
      '....kWWWWk......',
      '...kWWCCWWk.....',
      '..kWWCCCCWWk....',
      '.kGGGCCCCGGGk...',
      '.kGGGGGGGGGGk...',
      'kGGDDGGGGDDGGk..',
      'kDDDDGGGGDDDDk..',
      'kDDDDddddDDDDk..',
      'kkkkkkkkkkkkkk..',
      '.ssssssssssss...',
      '................',
      '................'
    ],
    vault: [
      '.....kkkkkk.....',
      '...kkCCCCCCkk...',
      '..kCCBBBBBBCCk..',
      '.kCBBBBBBBBBBCk.',
      'kCBBCCCCCCCCBBCk',
      'kBBBBBBBBBBBBBBk',
      'kkkkkkkkkkkkkkkk',
      '.kGGGGGGGGGGGGk.',
      '.kGGCCGGGGCCGGk.',
      '.kGGGGddddGGGGk.',
      '.kGGGGdCCdGGGGk.',
      '.kSSSSdCCdSSSSk.',
      '.kkkkkkkkkkkkkk.',
      '..ssssssssssss..',
      '................',
      '................'
    ]
  };

  function buildLandmarkSprites(nightLit) {
    const pal = {
      k: '#141820',
      R: '#d84038', r: '#f07860',
      B: '#3868b8', b: '#6898e8',
      W: '#f4f0e0',
      S: '#c8c4b0',
      G: '#788498',
      C: '#58c8f8',
      Y: nightLit ? '#ffe858' : '#78b8e8',
      A: '#ff4030',
      d: '#603820',
      D: '#986030',
      s: 'rgba(12,18,28,0.42)'
    };
    const out = {};
    for (const [key, grid] of Object.entries(LANDMARK_GRIDS)) {
      out[key] = makeSprite(grid, pal, 1);
    }
    return out;
  }

  const SPRITES_DAY = buildLandmarkSprites(false);
  const SPRITES_NIGHT = buildLandmarkSprites(true);

  // Trainer Gold/Ethan sprites (16x16, 4 dirs x 2 frames)
  const TRAINER_PAL = {
    k: '#101418',
    R: '#e03030', // red cap & jacket
    Y: '#f8d030', // gold cap trim & backpack
    H: '#242838', // dark hair
    F: '#f8cfa0', // face skin
    W: '#f8f8f8', // white collar/shoes
    B: '#3060c0', // blue shorts/pants
    s: 'rgba(12,18,24,0.42)'
  };

  const TRAINER_SPRITES = {
    down: [
      makeSprite([
        '....kkkkkkkk....',
        '...kRRRRRRRRk...',
        '..kRRRRYYYYRRk..',
        '..kHHHHHHHHHHk..',
        '..kHFFFFFFFFHk..',
        '..kHFkFFFFkFHk..',
        '...kFFFFFFFFk...',
        '...kRRRRRRRRk...',
        '..kYRRWWWWWRYk..',
        '..kYRRRRRRRRYk..',
        '...kBBBBBBBBk...',
        '...kBBBkkBBBk...',
        '...kBBk..kBBk...',
        '...kWWk..kWWk...',
        '...kkkkkkkkkk...',
        '....ssssssss....'
      ], TRAINER_PAL),
      makeSprite([
        '....kkkkkkkk....',
        '...kRRRRRRRRk...',
        '..kRRRRYYYYRRk..',
        '..kHHHHHHHHHHk..',
        '..kHFFFFFFFFHk..',
        '..kHFkFFFFkFHk..',
        '...kFFFFFFFFk...',
        '..kYRRRRRRRRk...',
        '..kYRRWWWWWRRk..',
        '...kRRRRRRRRYk..',
        '...kBBBBBBBBk...',
        '..kBBBk..kBBk...',
        '..kWWk....kBBk..',
        '..kkkk....kWWk..',
        '..........kkkk..',
        '....ssssssss....'
      ], TRAINER_PAL)
    ],
    up: [
      makeSprite([
        '....kkkkkkkk....',
        '...kRRRRRRRRk...',
        '..kRRYYYYYYYYk..',
        '..kRRRRRRRRRRk..',
        '..kHHHHHHHHHHk..',
        '...kHHHHHHHHk...',
        '...kRYYYYYYRk...',
        '..kRRYYYYYYRRk..',
        '..kRRYYYYYYRRk..',
        '...kRRRRRRRRk...',
        '...kBBBBBBBBk...',
        '...kBBBkkBBBk...',
        '...kBBk..kBBk...',
        '...kWWk..kWWk...',
        '...kkkkkkkkkk...',
        '....ssssssss....'
      ], TRAINER_PAL),
      makeSprite([
        '....kkkkkkkk....',
        '...kRRRRRRRRk...',
        '..kRRYYYYYYYYk..',
        '..kRRRRRRRRRRk..',
        '..kHHHHHHHHHHk..',
        '...kHHHHHHHHk...',
        '...kRYYYYYYRk...',
        '..kRRYYYYYYRRk..',
        '..kRRYYYYYYRRk..',
        '...kRRRRRRRRk...',
        '...kBBBBBBBBk...',
        '..kBBBk..kBBk...',
        '..kWWk....kBBk..',
        '..kkkk....kWWk..',
        '..........kkkk..',
        '....ssssssss....'
      ], TRAINER_PAL)
    ],
    left: [
      makeSprite([
        '....kkkkkkk.....',
        '...kRRRRRRRk....',
        '..kYYRRRRRRRk...',
        '..kHHHHHHHHRk...',
        '..kFFFFHHHHHk...',
        '..kFkFFHHHHk....',
        '...kFFFFFHHk....',
        '...kRRRRRYYk....',
        '...kRWRRRYYk....',
        '...kRRRRRYYk....',
        '....kBBBBBBk....',
        '....kBBkBBk.....',
        '....kBBkBBk.....',
        '...kWWkkWWk.....',
        '...kkkkkkkk.....',
        '....ssssss......'
      ], TRAINER_PAL),
      makeSprite([
        '....kkkkkkk.....',
        '...kRRRRRRRk....',
        '..kYYRRRRRRRk...',
        '..kHHHHHHHHRk...',
        '..kFFFFHHHHHk...',
        '..kFkFFHHHHk....',
        '...kFFFFFHHk....',
        '...kRRRRRYYk....',
        '...kRWRRRYYk....',
        '...kRRRRRYYk....',
        '...kBBBBBBBk....',
        '..kBBk..kBBk....',
        '..kWWk...kBBk...',
        '..kkkk...kWWk...',
        '.........kkkk...',
        '....ssssss......'
      ], TRAINER_PAL)
    ],
    right: [
      makeSprite([
        '.....kkkkkkk....',
        '....kRRRRRRRk...',
        '...kRRRRRRRYYk..',
        '...kRHHHHHHHHk..',
        '...kHHHHHFFFFk..',
        '....kHHHHFFkFk..',
        '....kHHFFFFFk...',
        '....kYYRRRRRk...',
        '....kYYRRRWRk...',
        '....kYYRRRRRk...',
        '....kBBBBBBk....',
        '.....kBBkBBk....',
        '.....kBBkBBk....',
        '.....kWWkkWWk...',
        '.....kkkkkkkk...',
        '......ssssss....'
      ], TRAINER_PAL),
      makeSprite([
        '.....kkkkkkk....',
        '....kRRRRRRRk...',
        '...kRRRRRRRYYk..',
        '...kRHHHHHHHHk..',
        '...kHHHHHFFFFk..',
        '....kHHHHFFkFk..',
        '....kHHFFFFFk...',
        '....kYYRRRRRk...',
        '....kYYRRRWRk...',
        '....kYYRRRRRk...',
        '....kBBBBBBBk...',
        '....kBBk..kBBk..',
        '...kBBk...kWWk..',
        '...kWWk...kkkk..',
        '...kkkk.........',
        '......ssssss....'
      ], TRAINER_PAL)
    ]
  };

  // Golden Gym Badge 9x9 Sprite Factory (Cached for 60fps zero-GC rendering!)
  const BADGE_GRID = [
    '...kkk...',
    '..kHHGk..',
    '.kHGCCGk.',
    'kHGCCCCGk',
    'kHGCWWCGk',
    'kDGCCCCDk',
    '.kDGCCDk.',
    '..kDDDk..',
    '...kkk...'
  ];

  const badgeCache = new Map();
  function makeBadgeSprite(accentColor, earned, freshCanvas = false) {
    const key = `${accentColor || ''}:${earned ? 1 : 0}`;
    if (!freshCanvas && badgeCache.has(key)) return badgeCache.get(key);
    const spr = makeSprite(BADGE_GRID, earned ? {
      k: '#301c04',
      H: '#fff8b8',
      G: '#f8c830',
      D: '#b87410',
      C: accentColor || '#ffe066',
      W: '#ffffff'
    } : {
      k: '#101522',
      H: '#2c364c',
      G: '#242c40',
      D: '#181e2e',
      C: '#20283c',
      W: '#2e3852'
    }, 1);
    if (!freshCanvas) badgeCache.set(key, spr);
    return spr;
  }

  // Razor-sharp 4x5 Game Boy Color Pixel Bitmap Font (zero anti-aliasing blur!)
  const PX_FONT = {
    'A': ['0110','1001','1111','1001','1001'],
    'B': ['1110','1001','1110','1001','1110'],
    'C': ['0111','1000','1000','1000','0111'],
    'D': ['1110','1001','1001','1001','1110'],
    'E': ['1111','1000','1110','1000','1111'],
    'F': ['1111','1000','1110','1000','1000'],
    'G': ['0111','1000','1011','1001','0111'],
    'H': ['1001','1001','1111','1001','1001'],
    'I': ['111','010','010','010','111'],
    'J': ['0011','0001','0001','1001','0110'],
    'K': ['1001','1010','1100','1010','1001'],
    'L': ['1000','1000','1000','1000','1111'],
    'M': ['10001','11011','10101','10001','10001'],
    'N': ['1001','1101','1011','1001','1001'],
    'O': ['0110','1001','1001','1001','0110'],
    'P': ['1110','1001','1110','1000','1000'],
    'Q': ['0110','1001','1001','1010','0101'],
    'R': ['1110','1001','1110','1010','1001'],
    'S': ['0111','1000','0110','0001','1110'],
    'T': ['111','010','010','010','010'],
    'U': ['1001','1001','1001','1001','0110'],
    'V': ['1001','1001','1001','0110','0110'],
    'W': ['10001','10001','10101','11011','10001'],
    'X': ['1001','1001','0110','1001','1001'],
    'Y': ['101','101','010','010','010'],
    'Z': ['1111','0010','0100','1000','1111'],
    '0': ['0110','1011','1101','1001','0110'],
    '1': ['010','110','010','010','111'],
    '2': ['1110','0001','0110','1000','1111'],
    '3': ['1110','0001','0110','0001','1110'],
    '4': ['1001','1001','1111','0001','0001'],
    '5': ['1111','1000','1110','0001','1110'],
    '6': ['0111','1000','1110','1001','0110'],
    '7': ['1111','0001','0010','0100','0100'],
    '8': ['0110','1001','0110','1001','0110'],
    '9': ['0110','1001','0111','0001','1110'],
    '.': ['0','0','0','0','1'],
    '/': ['001','001','010','100','100'],
    '-': ['000','000','111','000','000'],
    '?': ['111','001','010','000','010'],
    '!': ['1','1','1','0','1'],
    ' ': ['00','00','00','00','00']
  };

  function measurePixelText(str) {
    const s = str.toUpperCase();
    let w = 0;
    for (let i = 0; i < s.length; i++) {
      const g = PX_FONT[s[i]] || PX_FONT[' '];
      w += g[0].length + (i < s.length - 1 ? 1 : 0);
    }
    return w;
  }

  function drawPixelText(str, x, y, color) {
    const s = str.toUpperCase();
    ctx.fillStyle = color;
    let cx = Math.round(x);
    const cy = Math.round(y);
    for (let i = 0; i < s.length; i++) {
      const g = PX_FONT[s[i]] || PX_FONT[' '];
      for (let r = 0; r < g.length; r++) {
        const row = g[r];
        for (let c = 0; c < row.length; c++) {
          if (row[c] === '1') ctx.fillRect(cx + c, cy + r, 1, 1);
        }
      }
      cx += g[0].length + 1;
    }
  }

  // Bayer 4x4 Ordered Dithering Matrix (authentic GBC Fog of War!)
  const BAYER4 = [
    [ 0,  8,  2, 10],
    [12,  4, 14,  6],
    [ 3, 11,  1,  9],
    [15,  7, 13,  5]
  ];

  // Fog cell resolution: 8x8 pixel cells (64 x 40) for smooth yet crisp pixel fog edges
  const FOG_CELL = 8;
  const FOG_COLS = W / FOG_CELL;
  const FOG_ROWS = H / FOG_CELL;
  let fogGrid = new Float32Array(FOG_COLS * FOG_ROWS);

  function recomputeFog() {
    fogGrid.fill(1.0); // 1.0 = full dark fog, 0.0 = crystal clear

    const litNodes = DATA.nodes.filter(n => isLit(n));
    const frontierNodes = DATA.nodes.filter(n => getEffectiveStatus(n) === 'frontier');

    // Clear visibility circles around Explored & Mastered towns
    for (let fr = 0; fr < FOG_ROWS; fr++) {
      const py = (fr + 0.5) * FOG_CELL;
      for (let fc = 0; fc < FOG_COLS; fc++) {
        const px = (fc + 0.5) * FOG_CELL;
        let minFog = 1.0;

        for (const n of litNodes) {
          const nx = n.x * TILE + 8;
          const ny = n.y * TILE + 8;
          const distTiles = Math.hypot(px - nx, py - ny) / TILE;
          const clearR = n.status === 'mastered' ? 3.55 : 3.15;
          const fadeR = clearR + 1.45;
          if (distTiles <= clearR) {
            minFog = 0.0;
            break;
          } else if (distTiles < fadeR) {
            const f = (distTiles - clearR) / (fadeR - clearR);
            if (f < minFog) minFog = f;
          }
        }

        // Subtle twilight border peek around Frontier Quest landmarks
        if (minFog > 0.34) {
          for (const fn of frontierNodes) {
            const nx = fn.x * TILE + 8;
            const ny = fn.y * TILE + 8;
            const distTiles = Math.hypot(px - nx, py - ny) / TILE;
            if (distTiles <= 1.25) {
              minFog = Math.min(minFog, 0.34);
            } else if (distTiles < 2.25) {
              const f = 0.34 + 0.66 * ((distTiles - 1.25) / 1.0);
              minFog = Math.min(minFog, f);
            }
          }
        }

        fogGrid[fr * FOG_COLS + fc] = minFog;
      }
    }

    // Also clear corridors along routes connecting two lit nodes
    for (const e of DATA.edges) {
      const a = nodeById[e.from];
      const b = nodeById[e.to];
      if (!isLit(a) || !isLit(b)) continue;
      const tilePts = getEdgeTilePath(a, b);
      for (const [tx, ty] of tilePts) {
        const cx = tx * TILE + 8;
        const cy = ty * TILE + 8;
        const rCells = 4;
        const fc0 = Math.max(0, Math.floor(cx / FOG_CELL) - rCells);
        const fc1 = Math.min(FOG_COLS - 1, Math.floor(cx / FOG_CELL) + rCells);
        const fr0 = Math.max(0, Math.floor(cy / FOG_CELL) - rCells);
        const fr1 = Math.min(FOG_ROWS - 1, Math.floor(cy / FOG_CELL) + rCells);
        for (let fr = fr0; fr <= fr1; fr++) {
          for (let fc = fc0; fc <= fc1; fc++) {
            const d = Math.hypot((fc + 0.5) * FOG_CELL - cx, (fr + 0.5) * FOG_CELL - cy) / TILE;
            if (d <= 1.15) fogGrid[fr * FOG_COLS + fc] = 0.0;
            else if (d < 2.05) {
              const f = (d - 1.15) / 0.9;
              fogGrid[fr * FOG_COLS + fc] = Math.min(fogGrid[fr * FOG_COLS + fc], f);
            }
          }
        }
      }
    }
  }
  recomputeFog();

  // =========================================================================
  // RENDERING PIPELINE
  // =========================================================================
  function drawTerrainTile(c, r, t, tick) {
    const x = c * TILE;
    const y = r * TILE;
    const h = hash2(c, r);

    if (t === 'grass' || t === 'tree') {
      // Gen 2 Johto lush green meadow
      ctx.fillStyle = '#68b848';
      ctx.fillRect(x, y, TILE, TILE);
      // Subtle pixel turf texture
      ctx.fillStyle = '#58a43c';
      if (h < 0.45) {
        ctx.fillRect(x + 2, y + 4, 2, 1);
        ctx.fillRect(x + 3, y + 3, 1, 2);
        ctx.fillRect(x + 10, y + 11, 2, 1);
        ctx.fillRect(x + 11, y + 10, 1, 2);
      } else if (h < 0.72) {
        ctx.fillRect(x + 5, y + 9, 2, 1);
        ctx.fillRect(x + 12, y + 3, 2, 1);
      }
      // Animated Gen 2 swaying wildflowers!
      if (t === 'grass' && h > 0.87) {
        const sway = (Math.floor(tick / 28) % 2 === 0) ? 0 : 1;
        const fx = x + 4 + sway;
        const fy = y + 5;
        ctx.fillStyle = '#287028';
        ctx.fillRect(fx + 1, fy + 3, 1, 2);
        ctx.fillStyle = (h > 0.93) ? '#f85858' : '#f8e048';
        ctx.fillRect(fx, fy + 1, 3, 1);
        ctx.fillRect(fx + 1, fy, 1, 3);
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(fx + 1, fy + 1, 1, 1);
      }
      if (t === 'tree') {
        ctx.drawImage(TREE_SPRITE, x, y);
      }
    } else if (t === 'sand') {
      ctx.fillStyle = '#ebd498';
      ctx.fillRect(x, y, TILE, TILE);
      ctx.fillStyle = '#d4b878';
      if (h > 0.5) {
        ctx.fillRect(x + 3, y + 5, 2, 1);
        ctx.fillRect(x + 11, y + 12, 2, 1);
      }
    } else if (t === 'water') {
      ctx.fillStyle = '#4088e0';
      ctx.fillRect(x, y, TILE, TILE);
      // 2-frame GBC animated ocean shimmer
      const wavePhase = (Math.floor(tick / 26) + (c + r)) % 2;
      ctx.fillStyle = '#80c8f8';
      const wx = wavePhase === 0 ? 2 : 5;
      ctx.fillRect(x + wx, y + 4, 4, 1);
      ctx.fillRect(x + wx + 1, y + 3, 2, 1);
      ctx.fillRect(x + ((wx + 7) % 11), y + 11, 4, 1);
      // Deep shore rim if adjacent to land on north
      if (r > 0 && terrain[r - 1][c] !== 'water') {
        ctx.fillStyle = '#2050a8';
        ctx.fillRect(x, y, TILE, 2);
      }
    } else if (t === 'road') {
      ctx.fillStyle = '#e4ca8c';
      ctx.fillRect(x, y, TILE, TILE);
      ctx.fillStyle = '#c4a464';
      ctx.fillRect(x, y, TILE, 1);
      ctx.fillRect(x, y + TILE - 1, TILE, 1);
      if (h > 0.45) {
        ctx.fillStyle = '#b89454';
        ctx.fillRect(x + 4, y + 6, 2, 1);
        ctx.fillRect(x + 11, y + 10, 2, 1);
      }
    } else if (t === 'bridge') {
      // Water underneath + wooden GBC plank bridge
      ctx.fillStyle = '#3878d0';
      ctx.fillRect(x, y, TILE, TILE);
      ctx.fillStyle = '#a86c34';
      ctx.fillRect(x + 1, y + 1, TILE - 2, TILE - 2);
      ctx.fillStyle = '#70441c';
      for (let py = 3; py < TILE - 1; py += 4) {
        ctx.fillRect(x + 1, y + py, TILE - 2, 1);
      }
      ctx.fillStyle = '#d49854';
      ctx.fillRect(x + 1, y + 1, TILE - 2, 1);
      ctx.fillRect(x + 1, y + 1, 2, TILE - 2);
      ctx.fillRect(x + TILE - 3, y + 1, 2, TILE - 2);
    } else if (t === 'ruin_ground') {
      ctx.fillStyle = '#84a468';
      ctx.fillRect(x, y, TILE, TILE);
      ctx.fillStyle = '#6c8854';
      ctx.fillRect(x + 2, y + 2, 4, 3);
      ctx.fillRect(x + 9, y + 10, 5, 3);
    } else if (t === 'mountain') {
      ctx.fillStyle = '#987048';
      ctx.fillRect(x, y, TILE, TILE);
      // Terraced pixel cliff face
      ctx.fillStyle = '#b88c5c';
      ctx.fillRect(x + 2, y + 2, 12, 4);
      ctx.fillStyle = '#684828';
      ctx.fillRect(x + 1, y + 7, 14, 2);
      ctx.fillRect(x + 3, y + 12, 10, 2);
      ctx.fillStyle = '#483018';
      ctx.fillRect(x, y + 14, TILE, 2);
    } else if (t === 'snow') {
      ctx.fillStyle = '#d8e4f0';
      ctx.fillRect(x, y, TILE, TILE);
      ctx.fillStyle = '#f8fcff';
      ctx.fillRect(x + 2, y + 2, 11, 5);
      ctx.fillStyle = '#9eb4cc';
      ctx.fillRect(x + 1, y + 9, 13, 2);
      ctx.fillRect(x + 4, y + 13, 9, 2);
    }
  }

  function drawEdges(tick) {
    for (const e of DATA.edges) {
      const a = nodeById[e.from];
      const b = nodeById[e.to];
      const stA = getEffectiveStatus(a);
      const stB = getEffectiveStatus(b);
      const bothLit = isLit(a) && isLit(b);
      const isFrontierEdge = (isLit(a) && stB === 'frontier') || (isLit(b) && stA === 'frontier');

      if (!bothLit && !isFrontierEdge && !scanFog) continue;

      const tilePts = getEdgeTilePath(a, b);
      ctx.save();
      ctx.beginPath();
      tilePts.forEach(([tx, ty], i) => {
        const px = tx * TILE + 8;
        const py = ty * TILE + 8;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });

      if (bothLit) {
        // Warm golden/amber causal route highlight
        ctx.strokeStyle = (e.kind === 'variant') ? 'rgba(248, 200, 48, 0.9)' : 'rgba(255, 242, 176, 0.78)';
        ctx.lineWidth = (e.kind === 'variant') ? 2.5 : 2;
        if (e.kind === 'variant') ctx.setLineDash([4, 3]);
        ctx.stroke();
      } else if (isFrontierEdge) {
        // Shimmering cyan-gold dashed quest trail into the frontier fog!
        const pulse = 0.55 + 0.35 * Math.sin(tick * 0.08);
        ctx.strokeStyle = `rgba(96, 232, 255, ${pulse.toFixed(2)})`;
        ctx.lineWidth = 2;
        ctx.setLineDash([3, 3]);
        ctx.lineDashOffset = -(tick * 0.15);
        ctx.stroke();
      } else if (scanFog) {
        ctx.strokeStyle = 'rgba(150, 170, 220, 0.38)';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([2, 3]);
        ctx.stroke();
      }
      ctx.restore();
    }
  }

  function drawLandmarks(tick, isNight) {
    const spriteBank = isNight ? SPRITES_NIGHT : SPRITES_DAY;

    for (const n of DATA.nodes) {
      const eff = getEffectiveStatus(n);
      const x = n.x * TILE;
      const y = n.y * TILE;

      if (eff === 'fog' && !scanFog) continue;

      ctx.save();
      if (eff === 'fog' && scanFog) {
        ctx.globalAlpha = 0.55;
      } else if (eff === 'frontier') {
        ctx.globalAlpha = 0.92;
      }

      const spr = spriteBank[n.sprite] || spriteBank.town;
      ctx.drawImage(spr, x, y - 2);

      // Olivine Lighthouse rotating warm beacon beam!
      if (n.sprite === 'lighthouse' && isLit(n)) {
        const ang = tick * 0.035;
        ctx.save();
        ctx.translate(x + 8, y + 1);
        ctx.rotate(ang);
        ctx.fillStyle = isNight ? 'rgba(255, 236, 120, 0.32)' : 'rgba(255, 244, 168, 0.16)';
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(26, -6);
        ctx.lineTo(26, 6);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }

      // Radio Tower blinking pixel red LED
      if (n.sprite === 'tower' && isLit(n) && (Math.floor(tick / 18) % 2 === 0)) {
        ctx.fillStyle = '#ff6050';
        ctx.fillRect(x + 6, y - 3, 4, 2);
      }

      // Silicon Forge animated pixel smoke puff
      if (n.sprite === 'forge' && isLit(n)) {
        const sy = (tick % 32) / 4;
        ctx.fillStyle = 'rgba(232, 236, 244, 0.65)';
        ctx.fillRect(x + 2 + Math.floor(Math.sin(tick * 0.1)), y - 3 - Math.floor(sy), 3, 2);
      }

      ctx.restore();
    }
  }

  function drawFogOfWar(tick) {
    const mode = timeModes[timeIdx];
    const baseDark = mode === 'nite' ? '#090e1c' : '#101830';
    const midDark = mode === 'nite' ? '#121b34' : '#1a2544';
    const cloudHi = '#26345c';

    // Step across 2x2 pixel blocks inside foggy cells using Bayer 4x4 ordered dithering
    // Super fast because clear cells (fog === 0) are skipped immediately!
    for (let fr = 0; fr < FOG_ROWS; fr++) {
      const cy = fr * FOG_CELL;
      for (let fc = 0; fc < FOG_COLS; fc++) {
        let fog = fogGrid[fr * FOG_COLS + fc];
        if (fog <= 0.02) continue;

        if (scanFog) fog *= 0.42;

        const cx = fc * FOG_CELL;
        if (fog >= 0.96 && !scanFog) {
          ctx.fillStyle = baseDark;
          ctx.fillRect(cx, cy, FOG_CELL, FOG_CELL);
          // Slow drifting GBC pixel fog cloud bands inside deep fog
          const drift = Math.floor(tick * 0.04);
          const ch = hash2(fc + Math.floor(drift / 3), fr);
          if (ch > 0.72) {
            ctx.fillStyle = midDark;
            ctx.fillRect(cx + 1, cy + 2, 6, 3);
            if (ch > 0.88) {
              ctx.fillStyle = cloudHi;
              ctx.fillRect(cx + 2, cy + 3, 4, 1);
            }
          }
          continue;
        }

        // Dithered edge using 2x2 pixel macro-dots against Bayer 4x4 threshold
        const threshold = fog * 16;
        ctx.fillStyle = (fog > 0.65) ? baseDark : midDark;
        for (let py = 0; py < FOG_CELL; py += 2) {
          const by = ((cy + py) >> 1) & 3;
          for (let px = 0; px < FOG_CELL; px += 2) {
            const bx = ((cx + px) >> 1) & 3;
            if (BAYER4[by][bx] < threshold) {
              ctx.fillRect(cx + px, cy + py, 2, 2);
            }
          }
        }
      }
    }
  }

  function drawOverlaysAndMarkers(tick) {
    // 1. Time-of-day Pokemon Gold/Silver palette tint
    const mode = timeModes[timeIdx];
    if (mode === 'dusk') {
      ctx.fillStyle = 'rgba(184, 72, 24, 0.20)';
      ctx.fillRect(0, 0, W, H);
    } else if (mode === 'nite') {
      ctx.fillStyle = 'rgba(14, 24, 68, 0.44)';
      ctx.fillRect(0, 0, W, H);
    }

    // 2. Landmark badges, frontier beacons, deep-fog ??? markers, and razor-sharp pixel tags
    for (const n of DATA.nodes) {
      const eff = getEffectiveStatus(n);
      const cx = n.x * TILE + 8;
      const cy = n.y * TILE + 8;
      const isSel = (n.id === selectedId);
      const isHov = (n.id === hoveredId);

      if (eff === 'frontier') {
        // Pulsing twilight quest beacon + orbiting fireflies right on the fog border!
        const pulse = 0.55 + 0.45 * Math.sin(tick * 0.1 + n.x);
        const bob = Math.round(Math.sin(tick * 0.1 + n.y) * 1.5);

        // Soft glowing halo
        ctx.fillStyle = `rgba(88, 232, 255, ${(0.18 * pulse).toFixed(2)})`;
        ctx.fillRect(cx - 10, cy - 10, 20, 20);

        // Orbiting pixel fireflies
        for (let k = 0; k < 2; k++) {
          const a = tick * 0.06 + k * Math.PI + n.x;
          const fx = Math.round(cx + Math.cos(a) * 10);
          const fy = Math.round(cy - 2 + Math.sin(a) * 6);
          ctx.fillStyle = k === 0 ? '#ffe868' : '#78f0ff';
          ctx.fillRect(fx, fy, 2, 2);
        }

        // Classic RPG Golden Quest "!" Badge above landmark
        const qx = cx - 4;
        const qy = cy - 19 + bob;
        ctx.fillStyle = '#141828';
        ctx.fillRect(qx - 1, qy - 1, 9, 10);
        ctx.fillStyle = '#58e8ff';
        ctx.fillRect(qx, qy, 7, 8);
        ctx.fillStyle = '#fff8c8';
        ctx.fillRect(qx + 1, qy + 1, 5, 6);
        ctx.fillStyle = '#b82820';
        ctx.fillRect(qx + 3, qy + 1, 1, 4);
        ctx.fillRect(qx + 3, qy + 6, 1, 1);
      } else if (eff === 'mastered') {
        // Gleaming Floating Golden Gym Badge + twinkling pixel stars!
        const bob = Math.round(Math.sin(tick * 0.09 + n.x) * 1.4);
        const badgeSpr = makeBadgeSprite(n.badgeColor, true);
        ctx.drawImage(badgeSpr, cx - 4, cy - 20 + bob);

        if ((tick + n.x * 7) % 36 < 12) {
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(cx + 6, cy - 21 + bob, 1, 3);
          ctx.fillRect(cx + 5, cy - 20 + bob, 3, 1);
        }
      } else if (eff === 'fog') {
        // Mysterious "???" shimmer in Deep Fog
        const pulse = 0.48 + 0.32 * Math.sin(tick * 0.05 + n.x * 2);
        const lbl = scanFog ? n.shortLabel : '???';
        const tw = measurePixelText(lbl);
        const tx = Math.max(4, Math.min(W - tw - 6, Math.round(cx - tw / 2)));
        const col = scanFog ? '#d8e8ff' : `rgba(130, 158, 220, ${pulse.toFixed(2)})`;
        drawPixelText(lbl, tx, cy - 2, col);
      }

      // Draw crisp GBC bitmap micro tag for explored, mastered, frontier
      if (eff !== 'fog') {
        const label = n.shortLabel;
        const tw = measurePixelText(label);
        const boxW = tw + 6;
        const boxH = 9;
        const bx = Math.max(3, Math.min(W - boxW - 3, Math.round(cx - boxW / 2)));
        const by = Math.min(H - boxH - 2, cy + 8);

        ctx.fillStyle = isSel
          ? '#fff2a0'
          : (eff === 'frontier' ? 'rgba(14, 38, 54, 0.92)' : 'rgba(16, 22, 36, 0.88)');
        ctx.fillRect(bx, by, boxW, boxH);

        ctx.strokeStyle = isSel
          ? '#181818'
          : (eff === 'mastered' ? '#f8c830' : (eff === 'frontier' ? '#58e8ff' : (isHov ? '#ffffff' : '#586888')));
        ctx.lineWidth = 1;
        ctx.strokeRect(bx + 0.5, by + 0.5, boxW - 1, boxH - 1);

        const txtCol = isSel
          ? '#181818'
          : (eff === 'mastered' ? '#ffe878' : (eff === 'frontier' ? '#a0f4ff' : '#f4f6fc'));
        drawPixelText(label, bx + 3, by + 2, txtCol);
      }

      // Selection / Hover Pixel Cursor Bracket
      if (isSel || isHov) {
        const cBob = Math.round(Math.sin(tick * 0.16) * 1.5);
        ctx.strokeStyle = isSel ? '#ffe848' : 'rgba(255,255,255,0.75)';
        ctx.lineWidth = 1;
        const rx = n.x * TILE - 1;
        const ry = n.y * TILE - 3;
        // 4 pixel corner brackets
        ctx.fillStyle = isSel ? '#ffe848' : '#ffffff';
        ctx.fillRect(rx, ry, 4, 1); ctx.fillRect(rx, ry, 1, 4);
        ctx.fillRect(rx + 14, ry, 4, 1); ctx.fillRect(rx + 17, ry, 1, 4);
        ctx.fillRect(rx, ry + 17, 4, 1); ctx.fillRect(rx, ry + 14, 1, 4);
        ctx.fillRect(rx + 14, ry + 17, 4, 1); ctx.fillRect(rx + 17, ry + 14, 1, 4);

        if (isSel) {
          // Bouncing GBC cursor arrow above selected landmark
          const ax = cx;
          const ay = ry - 6 + cBob;
          ctx.fillStyle = '#141820';
          ctx.fillRect(ax - 3, ay - 1, 7, 2);
          ctx.fillRect(ax - 2, ay + 1, 5, 2);
          ctx.fillRect(ax - 1, ay + 3, 3, 1);
          ctx.fillStyle = '#ff4838';
          ctx.fillRect(ax - 2, ay, 5, 1);
          ctx.fillRect(ax - 1, ay + 1, 3, 1);
          ctx.fillRect(ax, ay + 2, 1, 1);
        }
      }
    }

    // 3. Draw Playable Trainer (Gold/Ethan)
    const frameIdx = trainer.moving ? (Math.floor(trainer.stepFrame / 7) % 2) : 0;
    const tSpr = TRAINER_SPRITES[trainer.dir][frameIdx];
    ctx.drawImage(tSpr, Math.round(trainer.x - 8), Math.round(trainer.y - 13));

    // 4. Celebration / Reveal Pixel Particles
    for (let i = particles.length - 1; i >= 0; i--) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;
      p.vy += 0.04;
      p.life--;
      if (p.life <= 0) {
        particles.splice(i, 1);
        continue;
      }
      ctx.fillStyle = p.color;
      ctx.fillRect(Math.round(p.x), Math.round(p.y), p.size, p.size);
    }
  }

  function spawnBurst(node, colors) {
    const cx = node.x * TILE + 8;
    const cy = node.y * TILE + 4;
    for (let i = 0; i < 18; i++) {
      const a = (Math.PI * 2 * i) / 18 + Math.random() * 0.25;
      const spd = 0.7 + Math.random() * 1.4;
      particles.push({
        x: cx,
        y: cy,
        vx: Math.cos(a) * spd,
        vy: Math.sin(a) * spd - 0.8,
        size: Math.random() > 0.5 ? 2 : 1,
        color: colors[i % colors.length],
        life: 24 + Math.floor(Math.random() * 18)
      });
    }
  }

  // Trainer movement update
  function updateTrainer() {
    if (!trainer.moving || trainer.path.length === 0) {
      trainer.moving = false;
      return;
    }
    const target = trainer.path[0];
    const dx = target.x - trainer.x;
    const dy = target.y - trainer.y;
    const dist = Math.hypot(dx, dy);

    if (Math.abs(dx) >= Math.abs(dy)) {
      trainer.dir = dx >= 0 ? 'right' : 'left';
    } else {
      trainer.dir = dy >= 0 ? 'down' : 'up';
    }

    if (dist <= trainer.speed) {
      trainer.x = target.x;
      trainer.y = target.y;
      trainer.path.shift();
      if (trainer.path.length === 0) {
        trainer.moving = false;
        trainer.dir = 'down';
      }
    } else {
      trainer.x += (dx / dist) * trainer.speed;
      trainer.y += (dy / dist) * trainer.speed;
      trainer.stepFrame++;
      if (trainer.stepFrame % 12 === 0) sfxStep();
    }
  }

  // =========================================================================
  // UI BINDINGS (Dialogue Box, Battle Menu, Badge Case, Toast)
  // =========================================================================
  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById('toastBanner');
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2300);
  }

  async function copyText(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      showToast(label || 'PROMPT COPIED TO CLIPBOARD!');
    } catch (_) {
      // Fallback textarea copy
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); showToast(label || 'PROMPT COPIED!'); }
      catch (e) { showToast('COPY BLOCKED — SEE CONSOLE'); }
      document.body.removeChild(ta);
    }
  }

  function updateHUD() {
    let exploredCount = 0;
    let badgeCount = 0;
    let frontierCount = 0;
    for (const n of DATA.nodes) {
      const eff = getEffectiveStatus(n);
      if (eff === 'explored' || eff === 'mastered') exploredCount++;
      if (eff === 'mastered') badgeCount++;
      if (eff === 'frontier') frontierCount++;
    }
    document.getElementById('statExplored').textContent = `MAP ${exploredCount}/${DATA.nodes.length}`;
    document.getElementById('statBadges').textContent = `BADGES ${badgeCount}/${exploredCount}`;
    document.getElementById('statQuests').textContent = `QUESTS ${frontierCount}`;
    document.getElementById('btnExport').classList.toggle('hidden', !dirtyPreview);
    document.getElementById('btnReset').classList.toggle('hidden', !dirtyPreview);
  }

  function renderBadgeCase() {
    const grid = document.getElementById('badgeGrid');
    grid.innerHTML = '';
    // Show all explored/mastered nodes in the Gym Badge Case
    const gymNodes = DATA.nodes.filter(n => isLit(n));
    for (const n of gymNodes) {
      const earned = n.status === 'mastered';
      const btn = document.createElement('button');
      btn.className = 'badge-slot' + (earned ? ' earned' : '') + (n.id === selectedId ? ' selected' : '');
      btn.title = `${n.badgeName} — ${n.topic}`;

      const iconCanvas = makeBadgeSprite(n.badgeColor, earned, true);
      btn.appendChild(iconCanvas);

      const lbl = document.createElement('span');
      lbl.className = 'badge-slot-label';
      lbl.textContent = n.badgeName.replace(' Badge', '').toUpperCase();
      btn.appendChild(lbl);

      btn.addEventListener('click', () => selectNode(n.id, true));
      grid.appendChild(btn);
    }
  }

  function renderDialogue() {
    const n = nodeById[selectedId];
    if (!n) return;
    const eff = getEffectiveStatus(n);

    const statusLabels = {
      explored: 'EXPLORED · TEXTBOOK',
      mastered: '★ GYM BADGE MASTERED',
      frontier: '! FRONTIER QUEST',
      fog: 'FOG OF WAR · LOCKED'
    };

    document.getElementById('dlgTown').textContent = (eff === 'fog' && !scanFog) ? '??? (UNCHARTED)' : n.name.toUpperCase();
    const stEl = document.getElementById('dlgStatus');
    stEl.textContent = statusLabels[eff];
    stEl.className = `dlg-status ${eff}`;

    document.getElementById('dlgTopic').textContent = (eff === 'fog' && !scanFog)
      ? 'Hidden Region in iCloud Drive/Loom/raw/cs336-llm/'
      : n.topic;
    document.getElementById('dlgSource').textContent = (eff === 'fog' && !scanFog)
      ? 'Unlock an adjacent Frontier Quest (or toggle SCAN FOG) to reveal exact chapters.'
      : `Source: ${n.sourceRef}`;
    document.getElementById('dlgSummary').textContent = (eff === 'fog' && !scanFog)
      ? 'Dense Johto fog covers this territory. Clear the glowing Frontier Quest(s) bordering your explored textbook to open this route.'
      : n.summary;

    // Connected prerequisites / neighbors
    const prereqEl = document.getElementById('dlgPrereq');
    prereqEl.innerHTML = '';
    const neighbors = (adj[n.id] || []).map(x => nodeById[x.to]);
    if (neighbors.length > 0) {
      const labelSpan = document.createElement('span');
      labelSpan.textContent = eff === 'fog' ? 'Approach via:' : 'Connected routes:';
      prereqEl.appendChild(labelSpan);
      for (const nb of neighbors) {
        const nbEff = getEffectiveStatus(nb);
        if (nbEff === 'fog' && !scanFog && eff !== 'fog') continue;
        const chip = document.createElement('button');
        chip.className = 'prereq-chip';
        chip.textContent = (nbEff === 'fog' && !scanFog) ? '???' : nb.shortLabel;
        chip.addEventListener('click', () => selectNode(nb.id, true));
        prereqEl.appendChild(chip);
      }
    }

    // Battle-Menu Command Buttons
    const box = document.getElementById('actionButtons');
    box.innerHTML = '';

    if (eff === 'explored' || eff === 'mastered') {
      if (n.obsidianFile) {
        const a = document.createElement('a');
        a.className = 'menu-cmd primary';
        a.href = `obsidian://open?vault=${encodeURIComponent(DATA.vaultName || 'markdown')}&file=${encodeURIComponent(n.obsidianFile)}`;
        a.textContent = 'OPEN IN OBSIDIAN';
        box.appendChild(a);
      }

      const quizBtn = document.createElement('button');
      quizBtn.className = 'menu-cmd';
      quizBtn.textContent = 'GYM CHALLENGE (GRILL)';
      quizBtn.addEventListener('click', () => {
        sfxSelect();
        const prompt = n.quizPrompt || `使用 socratic-tutor + feynman-perspective 拷打我 ${n.topic}，确认我是否真正理解。`;
        copyText(prompt, `COPIED ${n.shortLabel} GRILL PROMPT!`);
      });
      box.appendChild(quizBtn);

      const badgeBtn = document.createElement('button');
      badgeBtn.className = 'menu-cmd';
      badgeBtn.textContent = eff === 'mastered' ? 'REVOKE BADGE (DEMO)' : 'AWARD GOLD BADGE';
      badgeBtn.addEventListener('click', () => {
        n.status = (n.status === 'mastered') ? 'explored' : 'mastered';
        dirtyPreview = true;
        recomputeFog();
        updateHUD();
        renderDialogue();
        renderBadgeCase();
        if (n.status === 'mastered') {
          sfxBadge();
          spawnBurst(n, ['#fff8b0', '#f8c830', '#ffe066', n.badgeColor || '#ffffff']);
          showToast(`★ EARNED ${n.badgeName.toUpperCase()}!`);
        } else {
          sfxSelect();
          showToast(`REMOVED ${n.badgeName.toUpperCase()}`);
        }
      });
      box.appendChild(badgeBtn);
    } else if (eff === 'frontier') {
      const questBtn = document.createElement('button');
      questBtn.className = 'menu-cmd quest';
      questBtn.textContent = 'COPY QUEST PROMPT';
      questBtn.addEventListener('click', () => {
        sfxSelect();
        const prompt = n.explorePrompt || `请基于 ${n.sourceRef} 带我用第一性原理学习 ${n.topic}，学透后再添加到教材。`;
        copyText(prompt, `COPIED QUEST: ${n.shortLabel}!`);
      });
      box.appendChild(questBtn);

      const clearBtn = document.createElement('button');
      clearBtn.className = 'menu-cmd primary';
      clearBtn.textContent = 'CLEAR FOG (PREVIEW)';
      clearBtn.addEventListener('click', () => {
        n.status = 'explored';
        dirtyPreview = true;
        recomputeFog();
        updateHUD();
        renderDialogue();
        renderBadgeCase();
        sfxReveal();
        spawnBurst(n, ['#78f0ff', '#a8ff98', '#ffffff', '#f8e068']);
        showToast(`FOG CLEARED: ${n.name.toUpperCase()} UNLOCKED!`);
      });
      box.appendChild(clearBtn);
    } else {
      // Deep Fog: offer direct jump to closest Frontier prerequisite
      const frontierNbs = neighbors.filter(nb => getEffectiveStatus(nb) === 'frontier');
      if (frontierNbs.length > 0) {
        for (const fn of frontierNbs.slice(0, 2)) {
          const jumpBtn = document.createElement('button');
          jumpBtn.className = 'menu-cmd quest';
          jumpBtn.textContent = `GO TO ${fn.shortLabel}`;
          jumpBtn.addEventListener('click', () => selectNode(fn.id, true));
          box.appendChild(jumpBtn);
        }
      }
      const scanBtn = document.createElement('button');
      scanBtn.className = 'menu-cmd';
      scanBtn.textContent = scanFog ? 'HIDE FOG SCANNER' : 'TOGGLE FOG SCANNER';
      scanBtn.addEventListener('click', toggleScan);
      box.appendChild(scanBtn);
    }
  }

  function selectNode(id, moveTrainer = true) {
    if (!nodeById[id]) return;
    selectedId = id;
    sfxSelect();
    if (moveTrainer) {
      const eff = getEffectiveStatus(nodeById[id]);
      if (eff !== 'fog' || scanFog) {
        walkTrainerTo(id);
      }
    }
    renderDialogue();
    renderBadgeCase();
  }

  // Controls
  function toggleScan() {
    scanFog = !scanFog;
    const btn = document.getElementById('btnScan');
    btn.classList.toggle('active', scanFog);
    sfxSelect();
    renderDialogue();
  }

  document.getElementById('btnTime').addEventListener('click', () => {
    timeIdx = (timeIdx + 1) % timeModes.length;
    const labels = { day: '☀ DAY', dusk: '🌇 DUSK', nite: '🌙 NITE' };
    document.getElementById('btnTime').textContent = labels[timeModes[timeIdx]];
    sfxSelect();
  });

  document.getElementById('btnScan').addEventListener('click', toggleScan);

  document.getElementById('btnSfx').addEventListener('click', () => {
    sfxEnabled = !sfxEnabled;
    const btn = document.getElementById('btnSfx');
    btn.textContent = sfxEnabled ? '🔊 SFX' : '🔇 SFX';
    btn.classList.toggle('active', sfxEnabled);
    if (sfxEnabled) sfxSelect();
  });

  document.getElementById('btnExport').addEventListener('click', () => {
    sfxSelect();
    copyText(JSON.stringify(DATA, null, 2), 'COPIED UPDATED ROADMAP.JSON!');
  });

  document.getElementById('btnReset').addEventListener('click', () => {
    for (const n of DATA.nodes) n.status = BASE_STATUS[n.id];
    dirtyPreview = false;
    recomputeFog();
    updateHUD();
    renderDialogue();
    renderBadgeCase();
    sfxSelect();
    showToast('RESTORED TO ROADMAP.JSON STATE');
  });

  // Canvas pointer interaction
  function getCanvasCoords(ev) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((ev.clientX - rect.left) / rect.width) * W,
      y: ((ev.clientY - rect.top) / rect.height) * H
    };
  }

  function findNodeAt(px, py) {
    let best = null;
    let bestD = 18;
    for (const n of DATA.nodes) {
      const cx = n.x * TILE + 8;
      const cy = n.y * TILE + 8;
      const d = Math.hypot(px - cx, py - cy);
      if (d < bestD) {
        bestD = d;
        best = n;
      }
    }
    return best;
  }

  canvas.addEventListener('mousemove', (ev) => {
    const pt = getCanvasCoords(ev);
    const hit = findNodeAt(pt.x, pt.y);
    hoveredId = hit ? hit.id : null;
    canvas.style.cursor = hit ? 'pointer' : 'default';
  });

  canvas.addEventListener('mouseleave', () => { hoveredId = null; });

  canvas.addEventListener('click', (ev) => {
    canvas.focus();
    const pt = getCanvasCoords(ev);
    const hit = findNodeAt(pt.x, pt.y);
    if (hit) selectNode(hit.id, true);
  });

  // Keyboard navigation (WASD / Arrows move along connected routes; Tab cycles Frontier Quests)
  window.addEventListener('keydown', (ev) => {
    if (ev.target && (ev.target.tagName === 'INPUT' || ev.target.tagName === 'TEXTAREA')) return;
    const dirs = {
      ArrowUp: [0, -1], KeyW: [0, -1],
      ArrowDown: [0, 1], KeyS: [0, 1],
      ArrowLeft: [-1, 0], KeyA: [-1, 0],
      ArrowRight: [1, 0], KeyD: [1, 0]
    };
    if (dirs[ev.code]) {
      ev.preventDefault();
      const [dx, dy] = dirs[ev.code];
      const cur = nodeById[selectedId];
      let bestNb = null;
      let bestScore = -Infinity;
      for (const e of adj[cur.id] || []) {
        const nb = nodeById[e.to];
        const vx = nb.x - cur.x;
        const vy = nb.y - cur.y;
        const len = Math.hypot(vx, vy) || 1;
        const dot = (vx / len) * dx + (vy / len) * dy;
        if (dot > 0.35 && dot - len * 0.02 > bestScore) {
          bestScore = dot - len * 0.02;
          bestNb = nb;
        }
      }
      if (bestNb) selectNode(bestNb.id, true);
    } else if (ev.code === 'Tab') {
      const quests = DATA.nodes.filter(n => getEffectiveStatus(n) === 'frontier');
      if (quests.length > 0) {
        ev.preventDefault();
        const curIdx = quests.findIndex(q => q.id === selectedId);
        const nextQ = quests[(curIdx + 1) % quests.length];
        selectNode(nextQ.id, true);
      }
    }
  });

  // Main Animation Loop
  let tick = 0;
  function frame() {
    tick++;
    updateTrainer();

    const isNight = (timeModes[timeIdx] !== 'day');

    // 1. Terrain tiles
    for (let r = 0; r < ROWS; r++) {
      for (let c = 0; c < COLS; c++) {
        drawTerrainTile(c, r, terrain[r][c], tick);
      }
    }

    // 2. Glowing causal & frontier route highlights
    drawEdges(tick);

    // 3. Landmark pixel sprites
    drawLandmarks(tick, isNight);

    // 4. Authentic GBC Bayer-dithered Fog of War
    drawFogOfWar(tick);

    // 5. Time-of-day wash, Quest beacons, Golden Gym Badges, Labels & Trainer Gold
    drawOverlaysAndMarkers(tick);

    requestAnimationFrame(frame);
  }

  // Init HUD & start
  document.getElementById('worldTitle').textContent = `${DATA.worldTitle || 'LLM JOHTO'} · POKÉGEAR MAP`;
  document.getElementById('worldSubtitle').textContent = DATA.subtitle || 'Fog of War Knowledge Map';
  updateHUD();
  renderDialogue();
  renderBadgeCase();
  requestAnimationFrame(frame);
})();
</script>
</body>
</html>
"""


def main():
    if len(sys.argv) < 3:
        print("Usage: render_world_map.py <roadmap.json> <output.html> [extra_output.html ...]")
        sys.exit(1)

    roadmap_path = Path(sys.argv[1])
    outputs = [Path(p) for p in sys.argv[2:]]

    data = json.loads(roadmap_path.read_text(encoding="utf-8"))
    title = f"{data.get('worldTitle', 'LLM JOHTO')} — Fog of War Knowledge Map"
    roadmap_json = json.dumps(data, ensure_ascii=False, indent=2)

    html = (
        HTML_TEMPLATE
        .replace("__PAGE_TITLE__", title)
        .replace("__ROADMAP_JSON__", roadmap_json)
    )

    for out in outputs:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        print(f"Wrote {out} ({len(html.encode('utf-8')) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
