import { PAGE_HEIGHT, PAGE_MARGIN, PAGE_WIDTH, paginate } from "./sheet";

/** Images des pages (aperçu) et fichier PDF de la fiche, faits dans le navigateur. */
export type SheetPdf = { pages: string[]; blob: Blob };

const SCALE = 2;

/**
 * Dessine la fiche (`root`, large de PAGE_WIDTH, cases marquées `data-unit`) puis la coupe en
 * pages A4 sans couper une case ; chaque page est une image du PDF.
 */
export async function buildSheetPdf(root: HTMLElement, footer: string): Promise<SheetPdf> {
  const [{ default: html2canvas }, { jsPDF }] = await Promise.all([
    import("html2canvas-pro"),
    import("jspdf"),
  ]);
  await document.fonts.ready;
  const canvas = await html2canvas(root, { scale: SCALE, backgroundColor: "#ffffff", logging: false });
  const origin = root.getBoundingClientRect().top;
  const units = [...root.querySelectorAll<HTMLElement>("[data-unit]")].map((el) => {
    const r = el.getBoundingClientRect();
    return { top: r.top - origin, bottom: r.bottom - origin };
  });
  const ranges = paginate(units);
  const pdf = new jsPDF({ unit: "mm", format: "a4", compress: true });
  const pages: string[] = [];
  ranges.forEach(([start, end], i) => {
    const page = document.createElement("canvas");
    page.width = PAGE_WIDTH * SCALE;
    page.height = PAGE_HEIGHT * SCALE;
    const ctx = page.getContext("2d");
    if (!ctx) throw new Error("Le navigateur ne sait pas dessiner la fiche.");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, page.width, page.height);
    const h = (end - start) * SCALE;
    ctx.drawImage(canvas, 0, start * SCALE, canvas.width, h, 0, PAGE_MARGIN * SCALE, canvas.width, h);
    ctx.fillStyle = "#71717a";
    ctx.font = `${10 * SCALE}px sans-serif`;
    ctx.textAlign = "center";
    ctx.fillText(`${footer} · ${i + 1}/${ranges.length}`, page.width / 2, (PAGE_HEIGHT - 20) * SCALE);
    const image = page.toDataURL("image/jpeg", 0.92);
    pages.push(image);
    if (i > 0) pdf.addPage();
    pdf.addImage(image, "JPEG", 0, 0, 210, 297);
  });
  return { pages, blob: pdf.output("blob") };
}

/** Enregistre le PDF directement (sans passer par l'impression). */
export function downloadBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    a.remove();
    URL.revokeObjectURL(url);
  }, 1000);
}
