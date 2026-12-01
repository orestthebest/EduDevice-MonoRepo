// frontend/src/lib/server/quiz.js
// Alle Quiz-Aufrufe laufen über diese Funktion (Vertrag: backend/docs/QUIZ_API.md).
import { api } from './api.js';

export function quizApi(path, locals, { method = 'GET', json } = {}) {
	return api(path, { method, token: locals.token, json });
}

// Fehlertext aus der API-Antwort {"detail": "..."} holen (sonst fallback)
export async function errorText(res, fallback) {
	try {
		const data = await res.json();
		if (typeof data.detail === 'string') return data.detail;
	} catch {
		/* keine JSON-Antwort */
	}
	return fallback;
}