import { error, fail } from '@sveltejs/kit';
import { timetableApi } from '$lib/server/timetable.js';
import { m } from '$lib/paraglide/messages.js';

// Gruppen verwalten – nur Admins.
// Eine Gruppe ist frei benennbar (X, Y, MED, Robotik …) und kann SchülerInnen aus allen Klassen haben.
// Lehrkräfte wählen sie beim Anlegen eines Fachs -> nur die Mitglieder sind dann in dem Fach.
export async function load({ locals }) {
	if (locals.user.role !== 'admin') error(403, m.grp_err_admins_only());

	const res = await timetableApi('/groups', locals);
	if (!res.ok) error(res.status, m.grp_err_load());

	return { groups: await res.json() }; // [{ id, name, member_count }] nach Name
}

const isAdmin = (locals) => locals.user.role === 'admin';

// Name prüfen (gemeinsam für Anlegen und Umbenennen)
function readName(form) {
	const name = form.get('name')?.toString().trim() ?? '';
	if (!name || name.length > 50) return { error: m.grp_err_name() };
	return { name };
}

export const actions = {
	// Neue Gruppe (409 = Name gibt es schon, Groß/klein egal)
	create: async ({ request, locals }) => {
		if (!isAdmin(locals)) return fail(403, { error: m.grp_err_admins_only() });

		const { name, error } = readName(await request.formData());
		if (error) return fail(400, { error });

		const res = await timetableApi('/groups', locals, { method: 'POST', json: { name } });
		if (res.status === 409) return fail(409, { error: m.grp_err_taken({ name }) });
		if (!res.ok) return fail(res.status, { error: m.grp_err_save() });
		return { created: true };
	},

	// Umbenennen – Fächer und Stundenplan zeigen den neuen Namen automatisch (group_id)
	update: async ({ request, locals }) => {
		if (!isAdmin(locals)) return fail(403, { listError: m.grp_err_admins_only() });
		const form = await request.formData();

		const { name, error } = readName(form);
		if (error) return fail(400, { listError: error });

		const res = await timetableApi(`/groups/${Number(form.get('id'))}`, locals, { method: 'PATCH', json: { name } });
		if (res.status === 409) return fail(409, { listError: m.grp_err_taken({ name }) });
		if (!res.ok) return fail(res.status, { listError: m.grp_err_save() });
		return { updated: true };
	},

	// Löschen – benutzt ein Fach die Gruppe noch, antwortet die API mit 409
	delete: async ({ request, locals }) => {
		if (!isAdmin(locals)) return fail(403, { listError: m.grp_err_admins_only() });
		const id = Number((await request.formData()).get('id'));

		const res = await timetableApi(`/groups/${id}`, locals, { method: 'DELETE' });
		if (res.status === 409) return fail(409, { listError: m.grp_err_in_use() });
		if (!res.ok && res.status !== 404) return fail(res.status, { listError: m.grp_err_delete() });
		return { deleted: true };
	}
};
