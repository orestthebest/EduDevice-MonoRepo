// frontend/src/lib/server/timetable.js
// Alle Stundenplan-, Raum- und Gruppen-Aufrufe laufen über diese Funktion (Vertrag: backend/docs/API_FUER_OREST.md).
import { api } from './api.js';

export function timetableApi(path, locals, { method = 'GET', json } = {}) {
	return api(path, { method, token: locals.token, json });
}
