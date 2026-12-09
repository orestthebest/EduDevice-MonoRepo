import { error } from '@sveltejs/kit';
import { api, apiJson } from '$lib/server/api.js';
import { getLocale } from '$lib/paraglide/runtime.js';
import { m } from '$lib/paraglide/messages.js';
import { categoryLabel } from '$lib/grades.js';

// CSV-Export für die Lehrkraft des Fachs: alle Noten, eine Zeile pro Note.
// SchülerInnen ohne Note bekommen eine leere Zeile, damit niemand fehlt.
// Schnitt und Gesamtnote stehen in jeder Zeile der Person (zum Filtern in Excel).
// Für Excel: Strichpunkt als Trenner, BOM (damit ë/ç stimmen), Dezimalkomma außer Englisch.
export async function GET({ params, locals }) {
	if (locals.user.role !== 'lehrkraft') error(403, m.csv_err_forbidden());
	const token = locals.token;
	const base = `/subjects/${params.id}`;

	const subject = await apiJson(base, { token });
	if (subject.teacher_id !== locals.user.id) error(403, m.csv_err_forbidden());
	const [students, overview] = await Promise.all([
		apiJson(`${base}/students`, { token }),
		apiJson(`/statistics/class-subject/${params.id}`, { token })
	]);
	// Noten je Person (die API liefert einer Lehrkraft nur Noten aus eigenen Fächern)
	const gradesOf = await Promise.all(
		students.map((s) =>
			api(`/grades/${s.id}`, { token })
				.then((r) => (r.ok ? r.json() : []))
				.then((all) => all.filter((g) => g.class_subject_id === Number(params.id)))
		)
	);
	const summaryOf = new Map(overview.students.map((r) => [r.student_id, r.current]));

	const dec = getLocale() === 'en' ? '.' : ',';
	const num = (x) => (x == null ? '' : String(Math.round(x * 100) / 100).replace('.', dec));
	// Zelle absichern: Trenner/Anführungszeichen -> in "..."; = + - @ am Anfang -> keine Formel
	const cell = (v) => {
		let s = String(v ?? '');
		if (/^[=+\-@]/.test(s)) s = `'${s}`;
		return /[";\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
	};

	const rows = [
		[m.last_name(), m.first_name(), m.csv_class(), m.ge_date(), m.ge_category(), m.ge_grade(),
			m.ge_weight(), m.ov_col_average(), m.csv_rounded()]
	];
	students.forEach((s, i) => {
		const current = summaryOf.get(s.id) ?? {};
		const who = [s.last_name, s.first_name, s.class_name ?? ''];
		const sum = [num(current.raw), current.rounded ?? ''];
		const grades = [...gradesOf[i]].sort((a, b) => a.date.localeCompare(b.date));
		if (grades.length === 0) rows.push([...who, '', '', '', '', ...sum]);
		for (const g of grades) {
			rows.push([...who, g.date, categoryLabel(g.category), num(g.value), num(g.weight), ...sum]);
		}
	});
	const csv = '\uFEFF' + rows.map((r) => r.map(cell).join(';')).join('\r\n') + '\r\n';

	// Dateiname: Fach_Klasse_Datum.csv (ohne Zeichen, die Windows nicht mag)
	const classes = subject.class_names?.length ? subject.class_names.join('-') : subject.class_name;
	const name = `${subject.subject_name}_${classes}_${new Date().toISOString().slice(0, 10)}.csv`.replace(/[\\/:*?"<>|\s]+/g, '_');
	return new Response(csv, {
		headers: {
			'Content-Type': 'text/csv; charset=utf-8',
			'Content-Disposition': `attachment; filename="grades.csv"; filename*=UTF-8''${encodeURIComponent(name)}`
		}
	});
}