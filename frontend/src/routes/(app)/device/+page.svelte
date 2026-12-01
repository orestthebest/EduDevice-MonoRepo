<script>
	// E-Paper-Simulation (Ziel: Display-Auswahl für das EduDevice). Nur für Admins, nicht im Menü.
	// Zeigt das Gerät einer gewählten Schülerin / eines Schülers - auf jedem Display in seiner
	// echten Pixelgröße, mit seinen Graustufen und einer wählbaren Schriftgröße in mm.
	// Tasten wie am Gerät: 1 = Noten, 2 = Woche, ← → = blättern.
	import { goto } from '$app/navigation';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import EPaperFrame from '$lib/components/EPaperFrame.svelte';
	import DeviceGrades from '$lib/components/DeviceGrades.svelte';
	import DeviceWeek from '$lib/components/DeviceWeek.svelte';
	import { DISPLAYS, TEXT_MM, basePx, ppi, diagonalMm } from '$lib/device.js';
	import { m } from '$lib/paraglide/messages.js';

	let { data } = $props();

	let displayId = $state('4.26');
	let screen = $state('grades');
	let page = $state(0);
	let pages = $state(1);
	let textMm = $state(TEXT_MM);
	let epaper = $state(true);
	let realTime = $state(false);
	let realSize = $state(false);

	const display = $derived(DISPLAYS.find((d) => d.id === displayId));
	// neuer Bildschirm oder neues Display: Voll-Refresh und zurück auf Seite 1
	const refreshKey = $derived(`${displayId}-${screen}-${page}-${data.studentId}`);
	// größere Schrift -> weniger Seiten: nicht auf einer Seite stehen bleiben, die es nicht mehr gibt
	$effect(() => {
		if (page > pages - 1) page = Math.max(0, pages - 1);
	});

	// Klasse / SchülerIn wählen: steht in der URL, der Server lädt die Daten
	function choose(cls, student) {
		const q = new URLSearchParams();
		if (cls) q.set('class', cls);
		if (student) q.set('student', student);
		page = 0;
		goto(`?${q}`, { keepFocus: true, noScroll: true });
	}

	function show(next) {
		screen = next;
		page = 0;
	}
	function pick(id) {
		displayId = id;
		page = 0;
	}
	function onkeydown(e) {
		if (e.target.closest?.('input, select, textarea')) return;
		if (e.key === '1') show('grades');
		else if (e.key === '2') show('week');
		else if (e.key === 'ArrowRight' && page < pages - 1) page += 1;
		else if (e.key === 'ArrowLeft' && page > 0) page -= 1;
	}

	const fmt = (x) => x.toLocaleString(undefined, { maximumFractionDigits: 1 });
</script>

<svelte:window {onkeydown} />
<svelte:head><title>{m.dev_title()} · EduDevice</title></svelte:head>

<PageHeader title={m.dev_title()} subtitle={m.dev_sub()} />

<!-- Wessen Gerät: Klasse, dann SchülerIn -->
<div class="mb-4 flex flex-wrap items-end gap-4">
	<label class="text-xs font-medium text-subtle">
		<span class="mb-1 block">{m.dev_class()}</span>
		<select
			class="rounded-lg border border-line bg-white px-3 py-1.5 text-sm text-navy"
			value={data.classId ?? ''}
			onchange={(e) => choose(e.currentTarget.value, null)}
		>
			<option value="">{m.dev_choose()}</option>
			{#each data.classes as c (c.id)}
				<option value={c.id}>{c.name} ({c.school_year})</option>
			{/each}
		</select>
	</label>
	<label class="text-xs font-medium text-subtle">
		<span class="mb-1 block">{m.dev_student()}</span>
		<select
			class="rounded-lg border border-line bg-white px-3 py-1.5 text-sm text-navy disabled:opacity-50"
			value={data.studentId ?? ''}
			disabled={!data.classId}
			onchange={(e) => choose(data.classId, e.currentTarget.value)}
		>
			<option value="">{m.dev_choose()}</option>
			{#each data.students as s (s.id)}
				<option value={s.id}>{s.last_name} {s.first_name}</option>
			{/each}
		</select>
	</label>
</div>

{#if !data.stats}
	<p class="rounded-xl border border-line bg-white p-6 text-sm text-subtle">{m.dev_pick()}</p>
{:else}
	<!-- Auswahl: Display, Bildschirm, Schriftgröße -->
	<div class="mb-4 flex flex-wrap items-end gap-4">
		<div>
			<p class="mb-1 text-xs font-medium text-subtle">{m.dev_display()}</p>
			<div class="inline-flex flex-wrap gap-0.5 rounded-lg border border-line bg-white p-0.5">
				{#each DISPLAYS as d (d.id)}
					<button
						type="button"
						onclick={() => pick(d.id)}
						class="cursor-pointer rounded-md px-3 py-1.5 text-sm font-medium transition
						{displayId === d.id ? 'bg-accent-light text-accent-dark' : 'text-subtle hover:bg-surface hover:text-navy'}"
					>
						{d.label}
					</button>
				{/each}
			</div>
		</div>
		<div>
			<p class="mb-1 text-xs font-medium text-subtle">{m.dev_screen()}</p>
			<div class="inline-flex gap-0.5 rounded-lg border border-line bg-white p-0.5">
				{#each [['grades', m.dev_grades()], ['week', m.dev_week()]] as [key, label], i (key)}
					<button
						type="button"
						onclick={() => show(key)}
						class="cursor-pointer rounded-md px-3 py-1.5 text-sm font-medium transition
						{screen === key ? 'bg-accent-light text-accent-dark' : 'text-subtle hover:bg-surface hover:text-navy'}"
					>
						<span class="text-xs opacity-60">{i + 1}</span> {label}
					</button>
				{/each}
			</div>
		</div>
		{#if pages > 1}
			<div class="inline-flex items-center gap-1 rounded-lg border border-line bg-white p-0.5 text-sm">
				<button type="button" disabled={page === 0} onclick={() => (page -= 1)} class="cursor-pointer rounded-md px-2.5 py-1.5 disabled:opacity-30">←</button>
				<span class="px-1 tabular-nums">{page + 1}/{pages}</span>
				<button type="button" disabled={page >= pages - 1} onclick={() => (page += 1)} class="cursor-pointer rounded-md px-2.5 py-1.5 disabled:opacity-30">→</button>
			</div>
		{/if}
		<label class="text-xs font-medium text-subtle">
			<span class="mb-1 block">{m.dev_text()}: <span class="tabular-nums">{fmt(textMm)} mm</span></span>
			<input type="range" min="2.5" max="5" step="0.1" bind:value={textMm} class="w-40" />
		</label>
		<div class="flex flex-wrap gap-x-4 gap-y-1 text-sm text-subtle">
			<label class="inline-flex items-center gap-1.5"><input type="checkbox" bind:checked={epaper} /> {m.dev_epaper_look()}</label>
			<label class="inline-flex items-center gap-1.5"><input type="checkbox" bind:checked={realTime} /> {m.dev_real_refresh()}</label>
			<label class="inline-flex items-center gap-1.5"><input type="checkbox" bind:checked={realSize} /> {m.dev_actual_size()}</label>
		</div>
	</div>

	<div class="grid items-start gap-4 xl:grid-cols-[1fr_260px]">
		<EPaperFrame {display} {textMm} {epaper} {realSize} {realTime} {refreshKey}>
			{#if screen === 'grades'}
				<DeviceGrades stats={data.stats} {display} {textMm} {page} bind:pages />
			{:else}
				<DeviceWeek week={data.week} monday={data.monday} today={data.today} {display} {textMm} {page} bind:pages />
			{/if}
		</EPaperFrame>

		<!-- Daten des gewählten Displays -->
		<section class="rounded-xl border border-line bg-white p-4 text-sm">
			<h2 class="mb-2 text-base font-semibold">{m.dev_specs()} · {display.label}</h2>
			<dl class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5">
				<dt class="text-subtle">{m.dev_resolution()}</dt>
				<dd class="tabular-nums">{display.width} × {display.height} px</dd>
				<dt class="text-subtle">{m.dev_size()}</dt>
				<dd class="tabular-nums">{fmt(display.mm[0])} × {fmt(display.mm[1])} mm ({fmt(diagonalMm(display) / 25.4)}″)</dd>
				<dt class="text-subtle">{m.dev_density()}</dt>
				<dd class="tabular-nums">{ppi(display)} ppi</dd>
				<dt class="text-subtle">{m.dev_greys()}</dt>
				<dd class="tabular-nums">{display.levels}</dd>
				<dt class="text-subtle">{m.dev_refresh()}</dt>
				<dd>
					{m.dev_full({ s: fmt(display.refresh.full) })}<br />
					{display.refresh.partial ? m.dev_partial({ s: fmt(display.refresh.partial) }) : m.dev_no_partial()}
				</dd>
				<dt class="text-subtle">{m.dev_text()}</dt>
				<dd class="tabular-nums">{m.dev_text_value({ mm: fmt(textMm), px: basePx(display, textMm) })}</dd>
			</dl>
			<p class="mt-3 text-xs text-subtle">{m.dev_keys()}</p>
		</section>
	</div>
{/if}