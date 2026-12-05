import { fail } from '@sveltejs/kit';
import { api, apiJson } from '$lib/server/api.js';
import { excuseApi } from '$lib/server/excuses.js';
import { todayISO } from '$lib/format.js';
import { timetableApi } from '$lib/server/timetable.js';
import { toBlocks, PERIODS } from '$lib/timetable.js';

// Dashboard: neueste Materialien aus den eigenen Fächern (die API filtert nach Rolle)
// (Login-Check passiert schon in (app)/+layout.server.js)
export async function load({ locals }) {
	const [recentMaterials, excuses, attendance, timetable, alerts] = await Promise.all([
		apiJson('/materials/recent?limit=6', { token: locals.token }),
		excuseSummary(locals),
		attendanceToday(locals),
		timetableToday(locals),
		alertList(locals)
	]);
	return { recentMaterials, excuses, attendance, timetable, alerts };
}

// "Braucht Aufmerksamkeit": Warnungen aus dem nächtlichen Lauf (Lehrkräfte und Admins).
// Fehler dürfen das Dashboard nicht blockieren -> null (Karte wird ausgeblendet)
async function alertList(locals) {
	if (locals.user.role === 'schueler') return null;
	try {
		const res = await api('/alerts', { token: locals.token });
		return res.ok ? await res.json() : null;
	} catch {
		return null; // API nicht erreichbar
	}
}

export const actions = {
	// Warnung als gesehen markieren (gilt für alle, die sie sehen)
	seenAlert: async ({ request, locals }) => {
		const form = await request.formData();
		const res = await api(`/alerts/${Number(form.get('alert_id'))}/seen`, { method: 'POST', token: locals.token });
		if (!res.ok) return fail(res.status, { alertError: true });
		return { alertSeen: true };
	}
};

// Entschuldigungs-Karte am Dashboard.
// Fehler dürfen das Dashboard nicht blockieren -> dann null (Karte wird ausgeblendet)
async function excuseSummary(locals) {
	try {
		if (locals.user.role === 'schueler') {
			const [absRes, excRes] = await Promise.all([
				excuseApi('/attendance/me?unexcused=true', locals),
				excuseApi('/excuses/me', locals)
			]);
			if (!absRes.ok || !excRes.ok) return null;
			const [absences, excuses] = await Promise.all([absRes.json(), excRes.json()]);
			return {
				unexcused: absences.length,
				pending: excuses.filter((e) => e.status === 'pending').length,
				latest: excuses[0] ?? null // neueste zuerst
			};
		}
		if (locals.user.role !== 'schueler') {
			const res = await excuseApi('/excuses/class-teacher?status=pending', locals);
			if (!res.ok) return null;
			const pending = await res.json();
			return { pending: pending.length, latest: pending.slice(0, 3) };
		}

	} catch {
		/* API nicht erreichbar */
	}
	return null;
}


// Anwesenheits-Karte am Lehrer-Dashboard: heutige Stunden laut Stundenplan + ob schon erfasst.
// Fehler oder Wochenende dürfen das Dashboard nicht blockieren -> null bzw. leere Liste
async function attendanceToday(locals) {
	if (locals.user.role !== 'lehrkraft') return null;
	try {
		const token = locals.token;
		const date = todayISO();
		const subjects = (await apiJson('/subjects', { token })).filter((s) => s.teacher_id === locals.user.id);

		const perSubject = await Promise.all(
			subjects.map(async (s) => {
				const q = `class_subject_id=${s.id}`;
				const [slotsRes, histRes] = await Promise.all([
					api(`/attendance/slots?${q}&date=${date}`, { token }),
					api(`/attendance/history?${q}`, { token })
				]);
				if (!slotsRes.ok || !histRes.ok) return []; // 400 = Wochenende
				const [slots, history] = await Promise.all([slotsRes.json(), histRes.json()]);

				const done = new Set(history.filter((h) => h.date === date).map((h) => h.start_time));
				return slots.map((slot) => ({
					subjectId: s.id,
					subject: s.subject_name,
					className: s.class_name,
					start: slot.start_time.slice(0, 5),
					room: slot.room,
					recorded: done.has(slot.start_time)
				}));
			})
		);

		return { date, lessons: perSubject.flat().sort((a, b) => a.start.localeCompare(b.start)) };
	} catch {
		return null; // API nicht erreichbar
	}
}


// Stundenplan-Karte am Schüler-Dashboard: heutige Stunden, Doppelstunden zusammengefasst.
// Fehler dürfen das Dashboard nicht blockieren -> null (Karte wird ausgeblendet)
async function timetableToday(locals) {
	if (locals.user.role !== 'schueler') return null;
	try {
		const date = todayISO();
		const res = await timetableApi(`/timetable/week?user_id=${locals.user.id}&date=${date}`, locals);
		if (!res.ok) return null;
		const week = await res.json();

		const lessons = toBlocks(week.lessons.filter((l) => l.date === date))
			.sort((a, b) => a.from - b.from || a.col - b.col)
			.map((b) => ({
				subject: b.subject,
				color: b.color ?? null,
				teacher: b.teacher,
				room: b.room,
				cancelled: Boolean(b.cancelled),
				from: b.from,
				to: b.to,
				start: PERIODS[b.from - 1].start,
				end: PERIODS[b.to - 1].end
			}));

		return { date, dayOff: week.calendar?.find((d) => d.date === date && !d.has_lessons) ?? null, lessons };
	} catch {
		return null; // API nicht erreichbar
	}
}