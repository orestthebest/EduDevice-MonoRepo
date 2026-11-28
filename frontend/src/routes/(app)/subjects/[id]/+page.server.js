import { error, fail, redirect } from '@sveltejs/kit';
import { api, apiJson } from '$lib/server/api.js';
import { m } from '$lib/paraglide/messages.js';
import { gradeFromPercent, parseNumber, validGrade } from '$lib/grades.js';

// Fach + Materialien laden. Kein Zugriff -> API antwortet 404
export async function load({ params, locals }) {
	const token = locals.token;
	const base = `/subjects/${params.id}`;

	const res = await api(base, { token });
	if (res.status === 404) error(404, m.subj_err_not_found());
	if (!res.ok) error(res.status, m.subj_err_load());
	const subject = await res.json();

	// Schülerliste + Upload nur für den Lehrer des Fachs
	const isOwner = locals.user.role === 'lehrkraft' && subject.teacher_id === locals.user.id;

	const [materials, students, addableStudents, config, overview] = await Promise.all([
		apiJson(`${base}/materials`, { token }),
		isOwner ? apiJson(`${base}/students`, { token }) : [],
		isOwner ? apiJson(`${base}/addable-students`, { token }) : [],
		apiJson('/materials/config', { token }),
		// Übersicht der Noten (nur Lehrer des Fachs); klappt sie nicht, fehlt nur dieser Tab
		isOwner
			? api(`/statistics/class-subject/${params.id}`, { token }).then((r) => (r.ok ? r.json() : null))
			: null
	]);

	return {
		subject,
		materials,
		students,
		addableStudents,
		overview,
		allowedExtensions: config.allowed_extensions,
		maxSizeMb: config.max_size_mb
	};
}

export const actions = {
	// Material hochladen: Formular (file + title) wird direkt an die API weitergereicht.
	// Die API prüft Berechtigung, Dateityp, Größe und speichert die Datei.
	upload: async ({ request, params, locals }) => {
		const form = await request.formData();
		const file = form.get('file');
		const title = form.get('title')?.toString().trim();

		if (!(file instanceof File) || file.size === 0) {
			return fail(400, { title, error: m.subj_err_choose_file() });
		}
		if (!title || title.length > 150) {
			return fail(400, { title, error: m.subj_err_title() });
		}

		const res = await api(`/subjects/${params.id}/materials`, {
			method: 'POST',
			token: locals.token,
			form
		});

		if (res.status === 413) return fail(400, { title, error: m.subj_err_file_big() });
		if (res.status === 400) return fail(400, { title, error: m.subj_err_file_type()});
		if (res.status === 403) return fail(403, { title, error: m.subj_err_upload_forbidden()});
		if (!res.ok) return fail(res.status, { title, error: m.prof_err_upload() });

		return { uploaded: true };
	},

	// Klassenliste: eine Prüfung für viele Schüler auf einmal (POST /grades/batch).
	// Felder v_<student_id>; leere werden übersprungen. Bei der Schularbeit mit
	// "Prozent" wird hier in die Note umgerechnet - gespeichert wird nur die Note.
	addGrades: async ({ request, params, locals }) => {
		const form = await request.formData();
		const category = form.get('category')?.toString();
		const percent = category === 'schularbeit' && form.get('mode') === 'percent';
		const entries = [];
		for (const [key, raw] of form) {
			if (!key.startsWith('v_') || `${raw}`.trim() === '') continue;
			const number = parseNumber(raw);
			if (percent && !(number >= 0 && number <= 100)) return fail(400, { gradeError: m.ge_err_percent() });
			const value = percent ? gradeFromPercent(number) : number;
			if (!validGrade(category, value)) return fail(400, { gradeError: m.ge_err_value() });
			entries.push({ student_id: Number(key.slice(2)), value });
		}
		if (entries.length === 0) return fail(400, { gradeError: m.ge_err_empty() });

		const res = await api('/grades/batch', {
			method: 'POST',
			token: locals.token,
			json: {
				class_subject_id: Number(params.id),
				category,
				weight: parseNumber(form.get('weight')) || 1,
				date: form.get('date')?.toString() || undefined,
				entries
			}
		});
		if (res.status === 422) return fail(422, { gradeError: m.ge_err_value() });
		if (!res.ok) return fail(res.status, { gradeError: m.ge_err_save() });
		return { gradesSaved: entries.length };
	},
	
	// Schüler zum Fach hinzufügen (nur Schüler der Klasse des Fachs – prüft die API)
	addStudent: async ({ request, params, locals }) => {
		const form = await request.formData();
		const studentId = Number(form.get('student_id'));
		if (!studentId) return fail(400, { studentError: m.subj_err_choose_student() });

		const res = await api(`/subjects/${params.id}/students`, {
			method: 'POST',
			token: locals.token,
			json: { student_id: studentId }
		});

		if (!res.ok) return fail(res.status, { studentError: m.subj_err_student_add() });
		return { studentAdded: true };
	},

	// Schüler aus dem Fach entfernen
	removeStudent: async ({ request, params, locals }) => {
		const form = await request.formData();
		const res = await api(`/subjects/${params.id}/students/${Number(form.get('student_id'))}`, {
			method: 'DELETE',
			token: locals.token
		});

		if (!res.ok) return fail(res.status, { studentError: m.subj_err_student_remove() });
		return { studentRemoved: true };
	},

	// Material löschen (DB-Eintrag + Datei löscht die API)
	deleteMaterial: async ({ request, params, locals }) => {
		const form = await request.formData();
		const res = await api(`/subjects/${params.id}/materials/${Number(form.get('material_id'))}`, {
			method: 'DELETE',
			token: locals.token
		});

		if (res.status === 404) return fail(404, { deleteError: m.mat_err_not_found() });
		if (!res.ok) return fail(res.status, { deleteError: m.err_forbidden() });
		return { deleted: true };
	},

	// Ganzes Fach löschen, danach zurück zur Übersicht
	deleteSubject: async ({ params, locals }) => {
		const res = await api(`/subjects/${params.id}`, {
			method: 'DELETE',
			token: locals.token
		});

		if (res.status === 409) {
			return fail(409, {
				deleteError: m.subj_err_has_data()
			});
		}
		if (!res.ok) return fail(res.status, { deleteError: m.err_forbidden() });

		redirect(303, '/subjects');
	},

	// Fachbild hochladen (nur die Lehrkraft des Fachs – die API prüft das auch)
	uploadImage: async ({ request, params, locals }) => {
		const file = (await request.formData()).get('file');

		if (!(file instanceof File) || file.size === 0) {
			return fail(400, { imageError: m.prof_err_choose_image() });
		}
		if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
			return fail(400, { imageError: m.prof_err_image_type() });
		}
		if (file.size > 2 * 1024 * 1024) {
			return fail(400, { imageError: m.prof_err_image_size() });
		}

		const body = new FormData();
		body.append('file', file);
		const res = await api(`/subjects/${params.id}/image`, { method: 'PUT', token: locals.token, form: body });

		if (res.status === 413) return fail(400, { imageError: m.prof_err_image_size() });
		if (res.status === 400) return fail(400, { imageError: m.prof_err_image_invalid() });
		if (!res.ok) return fail(res.status, { imageError: m.prof_err_upload() });

		return { imageUpdated: true };
	},

	// Fachbild entfernen -> wieder Buch-Symbol
	removeImage: async ({ params, locals }) => {
		const res = await api(`/subjects/${params.id}/image`, { method: 'DELETE', token: locals.token });
		if (!res.ok) return fail(res.status, { imageError: m.prof_err_remove() });

		return { imageRemoved: true };
	}
};