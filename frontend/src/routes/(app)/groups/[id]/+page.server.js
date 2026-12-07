import { error, fail } from '@sveltejs/kit';
import { apiJson } from '$lib/server/api.js';
import { timetableApi } from '$lib/server/timetable.js';
import { m } from '$lib/paraglide/messages.js';

// Mitglieder einer Gruppe bearbeiten – nur Admins.
// Zeigt alle SchülerInnen nach Klassen; angehakt = Mitglied.
export async function load({ params, locals }) {
	if (locals.user.role !== 'admin') error(403, m.grp_err_admins_only());

	const token = locals.token;
	const id = Number(params.id);

	const [groups, members, classes] = await Promise.all([
		apiJson('/groups', { token }),
		apiJson(`/groups/${id}/members`, { token }), // 404 -> Fehlerseite
		apiJson('/classes', { token })
	]);

	const group = groups.find((g) => g.id === id);
	if (!group) error(404, m.grp_err_not_found());

	// SchülerInnen jeder Klasse
	const withStudents = await Promise.all(
		classes.map(async (c) => ({ id: c.id, name: c.name, students: await apiJson(`/classes/${c.id}/students`, { token }) }))
	);

	// Mitglieder, die in keiner Klasse (mehr) sind, trotzdem zeigen – sonst würden sie beim Speichern verschwinden
	const inClass = new Set(withStudents.flatMap((c) => c.students.map((s) => s.id)));
	const withoutClass = members
		.filter((s) => !inClass.has(s.student_id))
		.map((s) => ({ id: s.student_id, first_name: s.first_name, last_name: s.last_name, username: '' }));

	return {
		group,
		classes: withoutClass.length ? [...withStudents, { id: 0, name: m.grp_no_class(), students: withoutClass }] : withStudents,
		memberIds: members.map((s) => s.student_id)
	};
}

export const actions = {
	// Mitglieder genau so setzen (PUT) – die API passt alle Fächer mit dieser Gruppe automatisch an
	save: async ({ request, params, locals }) => {
		if (locals.user.role !== 'admin') return fail(403, { error: m.grp_err_admins_only() });

		const form = await request.formData();
		const ids = [...new Set(form.getAll('student_id').map(Number).filter((n) => Number.isInteger(n) && n > 0))];

		const res = await timetableApi(`/groups/${Number(params.id)}/members`, locals, { method: 'PUT', json: { student_ids: ids } });
		if (res.status === 400) return fail(400, { error: m.grp_err_not_student() });
		if (!res.ok) return fail(res.status, { error: m.grp_err_save_members() });
		return { saved: true };
	}
};
