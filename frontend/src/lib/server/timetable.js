// frontend/src/lib/server/timetable.js
// Alle Stundenplan-, Raum- und Gruppen-Aufrufe laufen über diese Funktion (Vertrag: backend/docs/API_FUER_OREST.md).
import { api } from './api.js';

export function timetableApi(path, locals, { method = 'GET', json } = {}) {
	return api(path, { method, token: locals.token, json });
}


// "09:35:00" -> "3rd period" (liegt die Zeit nicht im Raster: einfach die Uhrzeit)
export function periodLabel(time) {
	const p = periodOf(time);
	if (!p) return String(time).slice(0, 5);
	const suffix = p === 1 ? 'st' : p === 2 ? 'nd' : p === 3 ? 'rd' : 'th';
	return `${p}${suffix} period`;
}