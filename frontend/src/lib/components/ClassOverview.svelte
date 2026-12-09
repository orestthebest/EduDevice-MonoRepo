<script>
	// Übersicht für die Lehrkraft: alle SchülerInnen eines Fachs, wer am meisten
	// Aufmerksamkeit braucht zuerst (Reihenfolge kommt fertig von der API).
	// Klick auf eine Zeile -> Notenseite dieser Person.
	import Icon from '$lib/components/Icon.svelte';
	import { fmtGrade, shortDate, standingOf } from '$lib/grades.js';
	import { m } from '$lib/paraglide/messages.js';

	let { overview } = $props();

	const sum = $derived(overview.summary);
	const pct = (x) => `${Math.round(x * 100)} %`;

	// Farbe der Durchfall-Chance: ab 50 % rot, ab 25 % gelb, sonst grau
	const failTone = (p) => (p >= 0.5 ? 'bg-error/12 text-error' : p >= 0.25 ? 'bg-warning/15 text-[#b4730f]' : 'bg-surface text-subtle');
	// Fehlzeiten: über 20 % / 30 % rot, auf dem Weg dahin gelb
	const absenceTone = (status) =>
		status === 'exam_required' || status === 'not_assessable' ? 'text-error font-semibold' : status === 'trending' ? 'text-[#b4730f] font-semibold' : 'text-subtle';
</script>

<section class="rounded-xl border border-line bg-white p-4 sm:p-5">
	<div class="flex flex-wrap items-start justify-between gap-3">
		<div>
			<h2 class="text-base font-semibold">{m.ov_title()}</h2>
			<p class="mt-0.5 text-xs text-subtle">{m.ov_hint()}</p>
		</div>
		<!-- Alle Noten als CSV (Excel) herunterladen -->
		<a
			href="/subjects/{overview.class_subject_id}/export"
			download
			class="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-sm font-medium text-navy transition hover:bg-surface"
		>
			<Icon name="download" /> {m.csv_export()}
		</a>
	</div>

	<!-- Kurz zusammengefasst -->
	<div class="mt-3 flex flex-wrap gap-2 text-xs">
		<span class="rounded-md bg-surface px-2 py-1 text-subtle">
			{m.ov_class_mean()} <strong class="text-navy">{fmtGrade(sum.class_mean)}</strong>
		</span>
		{#if sum.n_failing}
			<span class="rounded-md px-2 py-1 {standingOf('failing').chip}">{standingOf('failing').label}: {sum.n_failing}</span>
		{/if}
		{#if sum.n_fragile}
			<span class="rounded-md px-2 py-1 {standingOf('fragile').chip}">{standingOf('fragile').label}: {sum.n_fragile}</span>
		{/if}
		{#if sum.n_secured}
			<span class="rounded-md px-2 py-1 {standingOf('ok').chip}">{m.ov_secured()}: {sum.n_secured}</span>
		{/if}
	</div>

	{#if overview.students.length === 0}
		<p class="mt-4 rounded-lg bg-surface px-3 py-6 text-center text-sm text-subtle">{m.ov_empty()}</p>
	{:else}
		<!-- Spaltenköpfe nur auf breiten Bildschirmen; am Handy stehen die Werte mit Beschriftung untereinander -->
		<div class="mt-4 hidden grid-cols-[1fr_5.5rem_7.5rem_6rem_4.5rem_1rem] gap-3 px-2 text-xs font-medium text-subtle sm:grid">
			<span>{m.ov_col_student()}</span>
			<span>{m.ov_col_average()}</span>
			<span>{m.ov_col_likely()}</span>
			<span>{m.ov_col_fail()}</span>
			<span>{m.ov_col_absence()}</span>
			<span></span>
		</div>

		<ul class="mt-1 divide-y divide-divider">
			{#each overview.students as st (st.student_id)}
				{@const standing = standingOf(st.standing)}
				<li>
					<a
						href="/grades?student={st.student_id}&subject={overview.class_subject_id}"
						aria-label={m.ov_open({ name: st.name })}
						class="grid grid-cols-2 items-center gap-x-3 gap-y-1 rounded-lg px-2 py-2.5 transition hover:bg-surface sm:grid-cols-[1fr_5.5rem_7.5rem_6rem_4.5rem_1rem]"
					>
						<!-- Name, Status, letzte Note -->
						<div class="col-span-2 min-w-0 sm:col-span-1">
							<p class="flex items-center gap-1.5 text-sm font-medium">
								<span class="truncate">{st.name}</span>
								{#if st.alerts?.length}
									<!-- offene Warnungen (Dashboard) -->
									<span
										title={m.alert_icon_tip({ n: st.alerts.length })}
										aria-label={m.alert_icon_tip({ n: st.alerts.length })}
										class="shrink-0 {st.alerts.some((a) => a.severity === 'critical') ? 'text-error' : 'text-[#b4730f]'}"
									>
										<Icon name="alert" class="size-3.5" />
									</span>
								{/if}
							</p>
							<p class="text-xs text-subtle">
								{#if st.possible.status === 'fail_unavoidable'}
									<span class="font-semibold text-error">{m.ov_cannot_pass()}</span>
								{:else}
									<span class="inline-flex items-center gap-1"><span class="size-1.5 rounded-full {standing.dot}"></span>{standing.label}</span>
								{/if}
								· {st.last_mark ? m.ov_last_mark({ date: shortDate(st.last_mark) }) : m.ov_no_marks()}
							</p>
						</div>

						<!-- Schnitt heute -->
						<p class="text-sm">
							<span class="text-xs text-subtle sm:hidden">{m.ov_col_average()} </span>
							<strong>{fmtGrade(st.current.raw)}</strong>
						</p>

						<!-- wahrscheinliche Endnote (Prognose, 80 %) -->
						<p class="text-sm">
							<span class="text-xs text-subtle sm:hidden">{m.ov_col_likely()} </span>
							{#if st.likely}
								{fmtGrade(st.likely.predicted, 1)}
								<span class="text-xs text-subtle">({fmtGrade(st.likely.low, 1)}–{fmtGrade(st.likely.high, 1)})</span>
							{:else}
								<span class="text-subtle">–</span>
							{/if}
						</p>

						<!-- Chance durchzufallen -->
						<p class="text-sm">
							<span class="text-xs text-subtle sm:hidden">{m.ov_col_fail()} </span>
							{#if st.fail_probability != null}
								<span class="rounded-md px-1.5 py-0.5 text-xs font-semibold {failTone(st.fail_probability)}">{pct(st.fail_probability)}</span>
							{:else}
								<span class="text-subtle">–</span>
							{/if}
						</p>

						<!-- Fehlzeiten -->
						<p class="text-sm">
							<span class="text-xs text-subtle sm:hidden">{m.ov_col_absence()} </span>
							{#if st.absence}
								<span class={absenceTone(st.absence.status)}>{pct(st.absence.rate)}</span>
							{:else}
								<span class="text-subtle">–</span>
							{/if}
						</p>

						<Icon name="next" class="hidden size-4 text-muted sm:block" />
					</a>
				</li>
			{/each}
		</ul>
	{/if}
</section>