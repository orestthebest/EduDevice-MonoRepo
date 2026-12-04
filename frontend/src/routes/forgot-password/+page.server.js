import { fail, redirect } from '@sveltejs/kit';
import { api } from '$lib/server/api.js';
import { m } from '$lib/paraglide/messages.js';

// Wer eingeloggt ist, braucht die Seite nicht
export function load({ locals }) {
	if (locals.user) redirect(303, '/');
}

export const actions = {
	// POST /auth/password-reset/request. Die API antwortet IMMER 202, auch wenn es die Adresse nicht gibt,
	// damit niemand herausfinden kann, welche E-Mails registriert sind -> wir zeigen immer denselben Text.
	default: async ({ request, getClientAddress }) => {
		const email = (await request.formData()).get('email')?.toString().trim();
		if (!email) return fail(400, { email, error: m.error_fill_all() });

		const res = await api('/auth/password-reset/request', {
			method: 'POST',
			clientIp: getClientAddress(), // Limit 3/min gilt pro IP
			json: { email }
		});

		if (res.status === 429) return fail(429, { email, error: m.forgot_too_many() });
		if (res.status === 422) return fail(400, { email, error: m.forgot_invalid_email() });
		if (!res.ok) return fail(res.status, { email, error: m.forgot_failed() });

		return { sent: true };
	}
};
