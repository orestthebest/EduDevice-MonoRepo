import { error, fail } from '@sveltejs/kit';
import { apiJson } from '$lib/server/api.js';
import { timetableApi } from '$lib/server/timetable.js';
import { errorText } from '$lib/server/quiz.js';
import { PERIODS, WEEKDAYS } from '$lib/timetable.js';
import { m } from '$lib/paraglide/messages.js';

// Stundenplan verwalten (M-4) – nur Admins. ?class=3 -> Stundenplan dieser Klasse
export async function load({ locals, url }) {
	if (locals.user.role !== 'admin') error(403, m.tt_err_admins_only());

	const token = locals.token;
	const [classes, allSubjects] = await Promise.all([
		apiJson('/classes', { token }),
		apiJson('/subjects', { token })
	]);
	if (classes.length === 0) return { classes, schoolClass: null, subjects: [], slots: [] };

	const schoolClass = classes.find((c) => c.id === Number(url.searchParams.get('class'))) ?? classes[0];

	const res = await timetableApi(`/timetable/class/${schoolClass.id}`, locals);
	if (!res.ok) error(res.status, await errorText(res, m.att_err_timetable()));

	return {
		classes,
		schoolClass,
		// Fächer dieser Klasse (class_subjects) – für Namen im Raster und später für den Dialog
		// inkl. Wahlfächer, an denen diese Klasse beteiligt ist (class_names)
		subjects: allSubjects.filter((s) => s.class_name === schoolClass.name || s.class_names?.includes(schoolClass.name)),
		slots: await res.json()
	};
}


const isAdmin = (locals) => locals.user.role === 'admin';

function parseJson(value, fallback) {
	try {
		return JSON.parse(value?.toString() ?? '');
	} catch {
		return fallback;
	}
}

// Formular -> Unterrichtseinheit prüfen (gemeinsam für Anlegen und Bearbeiten)
function readLesson(form) {
	const lesson = {
		class_subject_id: Number(form.get('class_subject_id')),
		weekday: form.get('weekday')?.toString() ?? '',
		period_from: Number(form.get('period_from')),
		period_to: Number(form.get('period_to')),
		room_id: Number(form.get('room_id')) || null // Raum aus der Liste, null = kein Raum
	};
	if (!lesson.class_subject_id) return { error: m.tt_err_choose_subject() };
	if (!WEEKDAYS.some((w) => w.key === lesson.weekday)) return { error: m.tt_err_choose_weekday() };
	if (!(lesson.period_from >= 1 && lesson.period_to <= PERIODS.length && lesson.period_from <= lesson.period_to)) {
		return { error: m.tt_err_range() };
	}
	return { lesson };
}

// Unterrichtseinheit anlegen (die API legt eine Zeile pro Stunde an und prüft Überschneidungen)
async function createLesson(locals, lesson) {
	const res = await timetableApi('/timetable', locals, { method: 'POST', json: lesson });
	if (res.ok) return { ok: true };
	return { status: res.status, error: await errorText(res, res.status === 409 ? m.tt_err_taken() : m.tt_err_save()) };
}

// Alle Stunden eines Blocks löschen (404 = schon weg, zählt als erledigt)
async function deleteSlots(locals, ids) {
	for (const id of ids) {
		const res = await timetableApi(`/timetable/${Number(id)}`, locals, { method: 'DELETE' });
		if (!res.ok && res.status !== 404) return { status: res.status, error: await errorText(res, m.tt_err_delete()) };
	}
	return { ok: true };
}

// Farbe gilt fürs ganze Fach (alle Stunden in allen Klassen) -> nur speichern, wenn sie geändert wurde
async function saveColor(locals, form, classSubjectId) {
	if (!form.has('color')) return null;
	const color = form.get('color')?.toString() || null; // "" = keine Farbe
	const before = form.get('color_before')?.toString() || null;
	if (color === before) return null;
	if (color && !/^#[0-9a-f]{6}$/i.test(color)) return m.tt_err_color();

	const res = await timetableApi(`/subjects/${classSubjectId}`, locals, { method: 'PATCH', json: { color } });
	return res.ok ? null : await errorText(res, m.tt_err_color());
}

export const actions = {
	// Neue Unterrichtseinheit: Fach + Wochentag + Stunden von–bis + Raum
	create: async ({ request, locals }) => {
		if (!isAdmin(locals)) return fail(403, { error: m.tt_err_admins_only() });
		const form = await request.formData();

		const { lesson, error } = readLesson(form);
		if (error) return fail(400, { error });

		const created = await createLesson(locals, lesson);
		if (!created.ok) return fail(created.status, { error: created.error });

		const colorError = await saveColor(locals, form, lesson.class_subject_id);
		if (colorError) return fail(400, { error: colorError });
		return { created: true };
	},

	// Block bearbeiten: alte Stunden löschen, neue anlegen.
	// Ist die neue Zeit belegt, wird der alte Block wiederhergestellt – es geht nichts verloren.
	update: async ({ request, locals }) => {
		if (!isAdmin(locals)) return fail(403, { error: m.tt_err_admins_only() });
		const form = await request.formData();

		const { lesson, error } = readLesson(form);
		if (error) return fail(400, { error });

		const old = parseJson(form.get('old'), null); // { ids, class_subject_id, weekday, period_from, period_to, room_id }
		if (!old?.ids?.length) return fail(400, { error: m.tt_err_not_found() });

		const removed = await deleteSlots(locals, old.ids);
		if (!removed.ok) return fail(removed.status, { error: removed.error });

		const created = await createLesson(locals, lesson);
		if (!created.ok) {
			const { ids, ...previous } = old;
			await createLesson(locals, previous);
			return fail(created.status, { error: created.error });
		}
		const colorError = await saveColor(locals, form, lesson.class_subject_id);
		if (colorError) return fail(400, { error: colorError });
		return { updated: true };
	},

	// Ganzen Block löschen
	delete: async ({ request, locals }) => {
		if (!isAdmin(locals)) return fail(403, { error: m.tt_err_admins_only() });
		const form = await request.formData();

		const old = parseJson(form.get('old'), null);
		if (!old?.ids?.length) return fail(400, { error: m.tt_err_not_found() });

		const removed = await deleteSlots(locals, old.ids);
		if (!removed.ok) return fail(removed.status, { error: removed.error });
		return { deleted: true };
	}
};
