<script>
	// Gerät, Bildschirm "Woche": Stundenplan Mo–Fr als Raster.
	// Fachkürzel immer, Raum nur wenn die Spalte breit genug ist. Heute ist invertiert,
	// entfallene Stunden sind durchgestrichen. Zu viele Stunden für die Höhe -> zwei Seiten.
	import { PERIODS, toBlocks, weekDays } from '$lib/timetable.js';
	import { sizeEm } from '$lib/device.js';
	import { m } from '$lib/paraglide/messages.js';
	import DeviceChrome from '$lib/components/DeviceChrome.svelte';

	let { week, monday, today, display, textMm, page = 0, pages = $bindable(1) } = $props();

	const em = $derived(sizeEm(display, textMm));
	const days = $derived(weekDays(monday));
	const blocks = $derived(toBlocks(week?.lessons ?? []));
	const lastPeriod = $derived(Math.max(6, ...blocks.map((b) => b.to)));
	const timeCol = $derived(em.w >= 34 ? 3.2 : 1.4); // breit: Uhrzeit, schmal: nur die Nummer
	const colEm = $derived((em.w - timeCol) / 5);
	const showRoom = $derived(colEm >= 6.5);

	// Höhe: Kopf 1.9 + Tage 1.5 + Fuß 1.6 em; eine Stunde mindestens 1.3 em
	const avail = $derived(em.h - 1.9 - 1.5 - 1.6);
	const perPage = $derived(Math.max(3, Math.floor(avail / 1.3)));
	$effect(() => {
		pages = Math.ceil(lastPeriod / perPage);
	});
	const first = $derived(page * perPage + 1);
	const last = $derived(Math.min(lastPeriod, first + perPage - 1));
	const rows = $derived(last - first + 1);
	const rowEm = $derived(avail / rows);

	// Stunden eines Tages auf dieser Seite (Blöcke auf die sichtbaren Stunden gekürzt).
	// Gruppenteilung (zwei Fächer gleichzeitig): nebeneinander, je halbe Breite
	function onPage(date) {
		const day = blocks.filter((b) => b.day === date && b.to >= first && b.from <= last);
		return day.map((b) => {
			const together = day.filter((o) => o.from <= b.to && o.to >= b.from);
			return {
				...b,
				top: Math.max(b.from, first) - first,
				span: Math.min(b.to, last) - Math.max(b.from, first) + 1,
				lane: together.indexOf(b),
				lanes: together.length
			};
		});
	}
	const offDay = (date) => week?.calendar?.find((d) => d.date === date && !d.has_lessons);
</script>

<DeviceChrome title={m.dev_week()} {page} {pages}>
	<div class="grid h-full" style="grid-template-columns:{timeCol}em repeat(5, 1fr);grid-template-rows:1.5em 1fr">
		<!-- Tage -->
		<span></span>
		{#each days as d (d.date)}
			<span
				class="flex items-center justify-center border-l-[0.05em] border-black text-[0.85em] font-bold {d.date === today
					? 'bg-black text-white'
					: ''}"
			>
				{d.label} {d.date.slice(8, 10)}.
			</span>
		{/each}

		<!-- Stunden -->
		<div class="relative border-t-[0.08em] border-black">
			{#each Array(rows) as _, i}
				{@const p = PERIODS[first + i - 1]}
				<span class="absolute inset-x-0 flex flex-col items-center justify-center text-[0.7em] leading-none" style="top:{(i * rowEm) / 0.7}em;height:{rowEm / 0.7}em">
					<span class="font-bold">{p.period}</span>
					{#if timeCol > 2}<span>{p.start}</span>{/if}
				</span>
			{/each}
		</div>
		{#each days as d (d.date)}
			<div class="relative border-t-[0.08em] border-l-[0.05em] border-black">
				{#each Array(rows) as _, i}
					<span class="absolute inset-x-0 border-b-[0.04em] border-[#999]" style="top:{(i + 1) * rowEm}em"></span>
				{/each}
				{#if offDay(d.date)}
					<span class="absolute inset-0 grid place-items-center text-center text-[0.75em]">{offDay(d.date).note ?? m.dev_day_off()}</span>
				{:else}
					{#each onPage(d.date) as b (`${b.class_subject_id}-${b.from}`)}
						<span
							class="absolute flex flex-col items-center justify-center overflow-hidden rounded-[0.15em] border-[0.08em] border-black bg-white leading-tight {b.cancelled
								? 'border-dashed line-through'
								: ''}"
							style="top:{b.top * rowEm + 0.08}em;height:{b.span * rowEm - 0.16}em;
								left:calc({(b.lane / b.lanes) * 100}% + 0.12em);width:calc({100 / b.lanes}% - 0.24em)"
						>
							<span class="max-w-full truncate px-[0.15em] font-bold">{b.subject}</span>
							{#if showRoom && b.span * rowEm >= 2.2}<span class="text-[0.7em]">{b.room ?? ''}</span>{/if}
						</span>
					{/each}
				{/if}
			</div>
		{/each}
	</div>
</DeviceChrome>