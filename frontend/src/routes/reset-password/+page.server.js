import { fail, redirect } from '@sveltejs/kit';
import { api } from '$lib/server/api.js';
import { m } from '$lib/paraglide/messages.js';

// Kein load mit Redirect: auch wer eingeloggt ist, soll den Link aus der Mail benutzen können.
export const actions = {
	// POST /auth/password-reset/confirm mit dem Token aus dem Link (#token=...)
	default: async ({ request, getClientAddress }) => {
		const data = await request.formData();
		const token = data.get('token')?.toString() ?? '';
		const password = data.get('password')?.toString() ?? '';
		const repeat = data.get('repeat')?.toString() ?? '';

		if (!token) return fail(400, { invalid: true });
		if (password.length < 8 || password.length > 72) return fail(400, { error: m.prof_err_password_length() });
		if (password !== repeat) return fail(400, { error: m.prof_err_password_mismatch() });

		const res = await api('/auth/password-reset/confirm', {
			method: 'POST',
			clientIp: getClientAddress(),
			json: { token, new_password: password }
		});

		if (res.status === 400) return fail(400, { invalid: true }); // ungültig, abgelaufen (30 Min.) oder schon benutzt
		if (res.status === 422) return fail(400, { error: m.prof_err_password_length() });
		if (res.status === 429) return fail(429, { error: m.forgot_too_many() });
		if (!res.ok) return fail(res.status, { error: m.prof_err_password_save() });

		// 204 = geklappt -> Login zeigt "Passwort geändert"
		redirect(303, '/login?reset=1');
	}
};
