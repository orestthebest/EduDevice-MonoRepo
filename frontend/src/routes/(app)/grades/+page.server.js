import { error, fail } from '@sveltejs/kit';
import { api, apiJson } from '$lib/server/api.js';
import { parseNumber, validGrade } from '$lib/grades.js';
import { m } from '$lib/paraglide/messages.js';

// Notenstatistiken der Schülersicht (Ziel-M-3).
//
// Gerechnet wird in der API (/statistics/student/{id}), nicht hier. Die
// Notenordnung steht damit an genau einer Stelle; eine zweite Rechnung im
// Frontend würde früher oder später andere Noten anzeigen als die API.
//
// Die Rechteprüfung liegt ebenfalls in der API: Ein Schüler bekommt dort nur
// die eigenen Daten, eine Lehrkraft nur ihre eigenen Fächer. Würde erst die
// Oberfläche filtern, lieferte die Schnittstelle die Daten weiterhin an jeden
// aus, der sie direkt abfragt.
export async function load({ locals, url }) {
	const { user, token } = locals;

	// Lehrkraft und Administration dürfen eine Schülerin oder einen Schüler
	// auswählen; für Schüler ist der Parameter wirkungslos, weil die API ihn
	// ohnehin ablehnt.
	const requested = Number(url.searchParams.get('student'));
	const studentId = user.role === 'schueler' ? user.id : requested || user.id;

	if (user.role !== 'schueler' && !requested) {
		error(400, m.grades_err_choose_student());
	}

	const stats = await apiJson(`/statistics/student/${studentId}`, { token });

	// Lehrkraft/Admin: die einzelnen Noten mit id (zum Ändern und Löschen) und die
	// eigenen Fächer dieser Person zum Eintragen. ?subject=… kommt aus der Übersicht
	// und macht das Fach auswählbar, auch wenn es dort noch keine Note gibt.
	let manage = null;
	if (user.role !== 'schueler') {
		const [grades, subjects] = await Promise.all([
			apiJson(`/grades/${studentId}`, { token }),
			apiJson('/subjects', { token })
		]);
		const wanted = Number(url.searchParams.get('subject')) || null;
		const graded = new Set(stats.subjects.map((s) => s.class_subject_id));
		manage = {
			grades,
			subjects: subjects.filter((s) => graded.has(s.id) || s.id === wanted),
			subjectId: wanted
		};
	}
	return { stats, isOwnView: studentId === user.id, manage };
}

// Noten eintragen, ändern, löschen (Lehrkraft). Die Regeln prüft auch die API;
// hier nur, damit die Fehlermeldung sofort und verständlich kommt.
function readGrade(form) {
	const category = form.get('category')?.toString();
	const value = parseNumber(form.get('value'));
	return {
		category,
		value,
		weight: parseNumber(form.get('weight')) || 1,
		date: form.get('date')?.toString() || undefined,
		ok: validGrade(category, value)
	};
}

export const actions = {
	addGrade: async ({ request, url, locals }) => {
		const form = await request.formData();
		const { ok, ...grade } = readGrade(form);
		if (!ok) return fail(400, { manageError: m.ge_err_value() });
		const res = await api('/grades', {
			method: 'POST',
			token: locals.token,
			json: {
				...grade,
				student_id: Number(url.searchParams.get('student')),
				class_subject_id: Number(form.get('class_subject_id'))
			}
		});
		if (!res.ok) return fail(res.status, { manageError: res.status === 422 ? m.ge_err_value() : m.ge_err_save() });
		return { manageDone: 'added' };
	},

	editGrade: async ({ request, locals }) => {
		const form = await request.formData();
		const { ok, ...grade } = readGrade(form);
		if (!ok) return fail(400, { manageError: m.ge_err_value() });
		const res = await api(`/grades/${Number(form.get('grade_id'))}`, {
			method: 'PATCH',
			token: locals.token,
			json: grade
		});
		if (!res.ok) return fail(res.status, { manageError: res.status === 422 ? m.ge_err_value() : m.ge_err_save() });
		return { manageDone: 'updated' };
	},

	deleteGrade: async ({ request, locals }) => {
		const form = await request.formData();
		const res = await api(`/grades/${Number(form.get('grade_id'))}`, {
			method: 'DELETE',
			token: locals.token
		});
		if (!res.ok) return fail(res.status, { manageError: m.ge_err_save() });
		return { manageDone: 'deleted' };
	}
};