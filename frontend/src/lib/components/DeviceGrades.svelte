<script>
	// Gerät, Bildschirm "Noten": Gesamtschnitt und alle Fächer, schwächstes zuerst.
	// Alles in em (= Grundschrift des Displays). Passt nicht alles drauf, wird geblättert.
	// Nur Schwarz/Weiß/Grau: der Status steht als Wort im Kästchen, nicht als Farbe.
	import { fmtGrade, standingOf } from '$lib/grades.js';
	import { sizeEm } from '$lib/device.js';
	import { m } from '$lib/paraglide/messages.js';
	import DeviceChrome from '$lib/components/DeviceChrome.svelte';

	let { stats, display, textMm, page = 0, pages = $bindable(1) } = $props();

	const em = $derived(sizeEm(display, textMm));
	const wide = $derived(em.w >= 34); // genug Platz für den wahrscheinlichen Bereich
	// verfügbare Höhe: Kopf 1.9 + Gesamtschnitt 3.4 + Fuß 1.6 em, je Fach 1.9 em
	const perPage = $derived(Math.max(1, Math.floor((em.h - 1.9 - 3.4 - 1.6) / 1.9)));
	const subjects = $derived(stats.subjects ?? []);
	$effect(() => {
		pages = Math.max(1, Math.ceil(subjects.length / perPage));
	});
	const shown = $derived(subjects.slice(page * perPage, (page + 1) * perPage));
	const overall = $derived(stats.overall ?? {});

	// Status ohne Farbe: gefährdet = invertiert, knapp = umrandet, ok = schlicht
	const BOX = {
		failing: 'bg-black text-white',
		fragile: 'border-[0.1em] border-black',
		ok: '',
		none: 'text-[#666]'
	};
</script>

<DeviceChrome title={m.dev_grades()} {page} {pages}>
	<!-- Gesamtschnitt -->
	<div class="flex items-center gap-[0.8em] border-b-[0.08em] border-black px-[0.6em] py-[0.35em]">
		<span class="text-[2.2em] leading-none font-bold tabular-nums">{fmtGrade(overall.raw)}</span>
		<span class="leading-tight">
			{m.dev_average()}
			<span class="block text-[0.8em]">
				{overall.n_at_risk ?? 0} {standingOf('failing').label} · {overall.n_fragile ?? 0} {standingOf('fragile').label}
			</span>
		</span>
	</div>

	{#if subjects.length === 0}
		<p class="p-[0.6em]">{m.dev_no_grades()}</p>
	{:else}
		<ul>
			{#each shown as s (s.class_subject_id)}
				{@const likely = s.forecast?.likely}
				<li class="flex h-[1.9em] items-center gap-[0.5em] border-b-[0.05em] border-[#888] px-[0.6em]">
					<span class="min-w-0 flex-1 truncate font-semibold">{s.subject_name}</span>
					{#if likely}
						<span class="shrink-0 text-[0.8em] tabular-nums">
							≈ {fmtGrade(likely.predicted, 1)}{#if wide}&nbsp;({fmtGrade(likely.low, 1)}–{fmtGrade(likely.high, 1)}){/if}
						</span>
					{/if}
					<span class="shrink-0 rounded-[0.2em] px-[0.3em] text-[0.75em] {BOX[s.standing] ?? ''}">
						{standingOf(s.standing).label}
					</span>
					<span class="w-[2.6em] shrink-0 text-right text-[1.15em] font-bold tabular-nums">{fmtGrade(s.current.raw)}</span>
				</li>
			{/each}
		</ul>
	{/if}
</DeviceChrome>