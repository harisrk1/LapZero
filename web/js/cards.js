// Share cards: draw a verdict / what-if / prediction onto a <canvas> and save
// it as a PNG, in portrait (1080x1350) or landscape (1200x675).

const SIZES = { portrait: [1080, 1350], landscape: [1200, 675] };
const GRADE_COLOR = { "A+": "#2fd68a", A: "#2fd68a", B: "#9fe07a", C: "#ffb224", D: "#ff8a4c", F: "#ff3355" };
const FONT = 'Inter, "Segoe UI", system-ui, -apple-system, Roboto, sans-serif';
const MONO = 'ui-monospace, "SF Mono", Menlo, Consolas, monospace';

function wrap(ctx, text, maxWidth) {
  const words = String(text).split(/\s+/);
  const lines = [];
  let line = "";
  for (const w of words) {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth && line) { lines.push(line); line = w; } else line = test;
  }
  if (line) lines.push(line);
  return lines;
}

/** Draw a card. Returns the canvas. */
export function drawCard(card, size = "portrait") {
  const [W, H] = SIZES[size];
  const land = size === "landscape";
  const c = document.createElement("canvas");
  c.width = W; c.height = H;
  const g = c.getContext("2d");
  const pad = land ? 64 : 80;

  g.fillStyle = "#07090c"; g.fillRect(0, 0, W, H);
  g.fillStyle = "#ff3355"; g.fillRect(0, 0, W, 8);
  g.strokeStyle = "#1e2630"; g.lineWidth = 2; g.strokeRect(24, 32, W - 48, H - 56);

  // Wordmark
  g.font = `800 ${land ? 34 : 40}px ${FONT}`;
  g.textBaseline = "top";
  const y0 = pad;
  g.fillStyle = "#e8edf2";
  const lap = "L A P";
  g.fillText(lap, pad, y0);
  g.fillStyle = "#ff3355";
  g.fillText("  Z E R O", pad + g.measureText(lap).width, y0);

  g.font = `600 ${land ? 20 : 24}px ${FONT}`;
  g.fillStyle = "#9aa6b2";
  g.fillText(card.kind, pad, y0 + (land ? 56 : 70));
  g.font = `700 ${land ? 30 : 38}px ${FONT}`;
  g.fillStyle = "#e8edf2";
  let y = y0 + (land ? 92 : 112);
  for (const l of wrap(g, card.title, W - 2 * pad)) { g.fillText(l, pad, y); y += land ? 38 : 48; }

  let textX = pad;
  if (card.grade) {
    g.font = `800 ${land ? 150 : 220}px ${MONO}`;
    g.fillStyle = GRADE_COLOR[card.grade] || "#e8edf2";
    g.fillText(card.grade, pad, y + 10);
    if (land) textX = pad + g.measureText(card.grade).width + 40; else y += 250;
  } else y += 20;

  g.font = `600 ${land ? 30 : 44}px ${FONT}`;
  g.fillStyle = "#e8edf2";
  const lines = wrap(g, card.headline, W - textX - pad).slice(0, land ? 5 : 8);
  let hy = land && card.grade ? y + 20 : y;
  for (const l of lines) { g.fillText(l, textX, hy); hy += land ? 40 : 58; }
  y = Math.max(y, hy) + 24;

  // Stats row
  const stats = (card.stats || []).slice(0, 3);
  if (stats.length) {
    const sw = (W - 2 * pad - (stats.length - 1) * 16) / stats.length;
    const sy = H - (land ? 190 : 300);
    stats.forEach(([k, v], i) => {
      const x = pad + i * (sw + 16);
      g.fillStyle = "#0d1116"; g.fillRect(x, sy, sw, land ? 92 : 130);
      g.strokeStyle = "#1e2630"; g.strokeRect(x, sy, sw, land ? 92 : 130);
      g.font = `600 ${land ? 16 : 22}px ${FONT}`; g.fillStyle = "#9aa6b2";
      g.fillText(String(k).toUpperCase(), x + 18, sy + 16);
      g.font = `700 ${land ? 34 : 48}px ${MONO}`; g.fillStyle = "#e8edf2";
      g.fillText(String(v), x + 18, sy + (land ? 42 : 56));
    });
  }

  g.font = `400 ${land ? 17 : 22}px ${FONT}`;
  g.fillStyle = "#9aa6b2";
  if (card.footer) g.fillText(card.footer, pad, H - (land ? 84 : 124));
  g.fillStyle = "#7d8996";
  g.font = `400 ${land ? 15 : 19}px ${FONT}`;
  g.fillText("lapzero · unofficial, not associated with the Formula 1 companies · Data via FastF1", pad, H - (land ? 60 : 92));
  return c;
}

/** Open a small dialog with both sizes, a preview and a download button. */
export function shareCard(card) {
  let dlg = document.getElementById("share-dialog");
  if (!dlg) {
    dlg = document.createElement("dialog");
    dlg.id = "share-dialog";
    dlg.style.cssText = "background:#0d1116;color:#e8edf2;border:1px solid #2a3440;border-radius:8px;max-width:min(560px,94vw);padding:16px";
    document.body.appendChild(dlg);
  }
  dlg.innerHTML = `<form method="dialog"><h2 class="label" style="margin-top:0">Share card</h2>
    <div class="row" role="radiogroup" aria-label="Size">
      <label class="row"><input type="radio" name="size" value="portrait" checked> 1080×1350</label>
      <label class="row"><input type="radio" name="size" value="landscape"> 1200×675</label></div>
    <div id="card-preview" style="margin:12px 0"></div>
    <div class="row"><a class="btn primary" id="card-dl" download="lapzero-card.png" href="#">Download PNG</a><button class="btn" value="close">Close</button></div></form>`;
  const draw = () => {
    const size = dlg.querySelector("input[name=size]:checked").value;
    const canvas = drawCard(card, size);
    canvas.style.cssText = "width:100%;height:auto;border:1px solid #1e2630;border-radius:4px";
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", `${card.kind}: ${card.headline}`);
    const prev = dlg.querySelector("#card-preview");
    prev.innerHTML = "";
    prev.appendChild(canvas);
    const a = dlg.querySelector("#card-dl");
    a.href = canvas.toDataURL("image/png");
    a.download = `lapzero-${card.kind.toLowerCase().replace(/\W+/g, "-")}-${size}.png`;
  };
  dlg.querySelectorAll("input[name=size]").forEach((r) => r.addEventListener("change", draw));
  draw();
  dlg.showModal();
}
