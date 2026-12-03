import { error } from '@sveltejs/kit';
import { apiJson } from '$lib/server/api.js';
import { timetableApi } from '$lib/server/timetable.js';
import { todayISO } from '$lib/format.js';
import { weekStart } from '$lib/timetable.js';

// E-Paper-Simulation: Werkzeug zur Display-Auswahl, nicht Teil der WebApp.
// Nicht im Menü, nur für Admins - alle anderen bekommen "nicht gefunden".
// Admin wählt Klasse und SchülerIn (?class=..&student=..) und sieht deren Gerät:
// dieselben Daten wie /grades und /timetable dieser Person.
export async function load({ locals, url }) {
	if (locals.user.role !== 'admin') error(404, 'Not Found');
	const token = locals.token;
	const classes = await apiJson('/classes', { token });
	const classId = Number(url.searchParams.get('class')) || null;
	const studentId = Number(url.searchParams.get('student')) || null;
	const students = classId ? await apiJson(`/classes/${classId}/students`, { token }) : [];

	const today = todayISO();
	const monday = weekStart(today);
	if (!studentId) return { classes, students, classId, studentId, stats: null, week: null, monday, today };

	const [stats, week] = await Promise.all([
		apiJson(`/statistics/student/${studentId}`, { token }),
		timetableApi(`/timetable/week?user_id=${studentId}&date=${monday}`, locals)
			.then((r) => (r.ok ? r.json() : null))
			.catch(() => null)
	]);
	return { classes, students, classId, studentId, stats, week, monday, today };
}