import { error, fail } from '@sveltejs/kit';
import { api, apiJson } from '$lib/server/api.js';
import { m } from '$lib/paraglide/messages.js';

// Konten anlegen – nur Admins.
// Lehrkräfte können sich nicht selbst registrieren (POST /auth/register legt nur SchülerInnen an),
// deshalb legt der Admin ihr Konto hier an (POST /users).
const ROLES = ['lehrkraft', 'schueler'];

export async function load({ locals, url }) {
	if (locals.user.role !== 'admin') error(403, m.usr_err_admins_only());

	// Liste unten: ?role=lehrkraft (Standard) oder ?role=schueler
	const role = ROLES.includes(url.searchParams.get('role')) ? url.searchParams.get('role') : 'lehrkraft';
	const users = await apiJson(`/users?role=${role}`, { token: locals.token });

	return { role, users }; // [{ id, first_name, last_name, username }] nach Nachname
}

export const actions = {
	create: async ({ request, locals }) => {
		if (locals.user.role !== 'admin') return fail(403, { error: m.usr_err_admins_only() });

		const form = await request.formData();
		const values = {
			first_name: form.get('first_name')?.toString().trim() ?? '',
			last_name: form.get('last_name')?.toString().trim() ?? '',
			username: form.get('username')?.toString().trim() ?? '',
			email: form.get('email')?.toString().trim() ?? '',
			role: form.get('role')?.toString() ?? ''
		};
		const password = form.get('password')?.toString() ?? '';

		if (!values.first_name || !values.last_name || !values.username || !values.email || !password) {
			return fail(400, { values, error: m.error_fill_all() });
		}
		if (!ROLES.includes(values.role)) return fail(400, { values, error: m.error_fill_all() });
		if (password.length < 8 || password.length > 72) {
			return fail(400, { values, error: m.prof_err_password_length() });
		}

		const res = await api('/users', { method: 'POST', token: locals.token, json: { ...values, password } });

		// 409 = Benutzername oder E-Mail gibt es schon
		if (res.status === 409) {
			const { detail } = await res.json();
			return fail(409, { values, error: detail?.includes('E-Mail') ? m.error_email_taken() : m.error_username_taken() });
		}
		if (res.status === 422) return fail(400, { values, error: m.error_invalid_input() });
		if (res.status === 403) return fail(403, { values, error: m.usr_err_admins_only() });
		if (!res.ok) return fail(res.status, { values, error: m.usr_err_failed() });

		// Passwort NICHT zurückschicken – der Admin hat es ja gerade selbst eingegeben/kopiert
		return { created: { name: `${values.first_name} ${values.last_name}`, username: values.username } };
	}
};
