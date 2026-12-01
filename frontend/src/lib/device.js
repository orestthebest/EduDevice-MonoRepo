// E-Paper-Simulation: die Displays zum Vergleichen (Angaben von Waveshare).
// mm = aktive Fläche (Breite, Höhe), levels = Graustufen, refresh in Sekunden.
// Größe und Schrift werden in Millimetern gedacht: dieselbe Schrift ist auf jedem
// Display gleich groß - auf einem kleinen Display passt deshalb weniger drauf.
export const DISPLAYS = [
	{ id: '4.2', label: '4.2″', width: 400, height: 300, levels: 4, mm: [84.8, 63.6], refresh: { full: 5, partial: 0.4 } },
	{ id: '4.26', label: '4.26″', width: 800, height: 480, levels: 4, mm: [92.8, 55.68], refresh: { full: 4, partial: 0.7 } },
	{ id: '5.83', label: '5.83″', width: 648, height: 480, levels: 2, mm: [119.23, 88.32], refresh: { full: 5, partial: null } },
	{ id: '6hd', label: '6″ HD', width: 1448, height: 1072, levels: 16, mm: [122.36, 90.58], refresh: { full: 1, partial: null } },
	{ id: '7.5', label: '7.5″', width: 800, height: 480, levels: 4, mm: [163.2, 97.92], refresh: { full: 4, partial: 0.4 } }
];

export const TEXT_MM = 3.2; // Grundschrift (Höhe eines em) in mm - Startwert des Reglers

export const pxPerMm = (d) => d.width / d.mm[0];
export const basePx = (d, mm = TEXT_MM) => Math.round(mm * pxPerMm(d));
export const ppi = (d) => Math.round(pxPerMm(d) * 25.4);
export const diagonalMm = (d) => Math.hypot(d.mm[0], d.mm[1]);

// Größe des Displays in "em" der Grundschrift: wie viel Text passt hin
export const sizeEm = (d, mm = TEXT_MM) => ({ w: d.width / basePx(d, mm), h: d.height / basePx(d, mm) });

// Für den SVG-Filter: n Graustufen zwischen Tinte und Papier (je Farbkanal 0..1)
const INK = [0.13, 0.13, 0.14];
const PAPER = [0.95, 0.94, 0.91];
export function levelTables(n) {
	return [0, 1, 2].map((c) =>
		Array.from({ length: n }, (_, k) => (INK[c] + ((PAPER[c] - INK[c]) * k) / (n - 1)).toFixed(3)).join(' ')
	);
}