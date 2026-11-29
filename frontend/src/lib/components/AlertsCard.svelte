<script>
	// "Braucht Aufmerksamkeit" am Lehrer-Dashboard: Warnungen aus dem nächtlichen Lauf.
	// Offene zuerst (die API sortiert), gesehene der letzten 14 Tage eingeklappt darunter.
	// Der Satz wird hier in der gewählten Sprache gebaut; ältere Warnungen ohne Zahlen
	// zeigen den englischen Satz aus der Datenbank.
	import { enhance } from '$app/forms';
	import Icon from '$lib/components/Icon.svelte';
	import { categoryLabel, fmtGrade, shortDate } from '$lib/grades.js';
	import { m } from '$lib/paraglide/messages.js';

	let { alerts } = $props();

	let showSeen = $state(false);
	const open = $derived(alerts.filter((a) => !a.seen));
	const seen = $derived(alerts.filter((a) => a.seen));

	const ICON = { fail_risk: 'alert', deterioration: 'trend-down' };
	const TONE = {
		critical: 'bg-error/12 text-error',
		warning: 'bg-warning/20 text-[#b4730f]',
		info: 'bg-accent-light text-accent-dark'
	};

	function text(a) {
		const p = a.params;
		if (p == null) return a.message;
		switch (a.type) {
			case 'fail_risk':
				return p.reason === 'unavoidable'
					? m.alert_fail_unavoidable({ high: fmtGrade(p.high) })
					: `${m.alert_fail_probability({ probability: Math.round(p.probability * 100), current: fmtGrade(p.current) })}` +
							(p.required != null ? ` ${m.alert_fail_required({ required: fmtGrade(p.required) })}` : '');
			case 'attendance_30':
				return m.alert_attendance_30({ rate: p.rate });
			case 'attendance_20':
				return m.alert_attendance_20({ rate: p.rate });
			case 'attendance_trend':
				return m.alert_attendance_trend({ projected: p.projected, rate: p.rate });
			case 'deterioration':
				return m.alert_deterioration({
					value: fmtGrade(p.value),
					category: categoryLabel(p.category),
					date: shortDate(p.date),
					usual: fmtGrade(p.usual, 1),
					spread: fmtGrade(p.spread, 1)
				});
			default:
				return a.message;
		}
	}
</script>

{#snippet row(a)}
	<!-- am Handy stehen die Knöpfe unter dem Text, sonst rechts daneben -->
	<li class="grid grid-cols-[2rem_1fr] gap-x-3 py-2.5 sm:grid-cols-[2rem_1fr_auto] {a.seen ? 'opacity-60' : ''}">
		<span class="grid size-8 shrink-0 place-items-center rounded-md {TONE[a.severity] ?? TONE.info}">
			<Icon name={ICON[a.type] ?? 'clock'} />
		</span>
		<div class="min-w-0 flex-1">
			<p class="text-sm">
				<span class="font-semibold">{a.student_name}</span>
				<span class="text-subtle">· {a.subject_name} · {a.class_name}</span>
			</p>
			<p class="text-sm">{text(a)}</p>
			<p class="mt-0.5 text-xs text-subtle">
				{shortDate(a.created_at.slice(0, 10))}
				{#if a.as === 'class_teacher'}· {m.alert_as_class_teacher()}{/if}
			</p>
		</div>
		<div class="col-start-2 mt-1.5 flex items-center gap-3 sm:col-start-3 sm:row-start-1 sm:mt-0 sm:self-start">
			{#if a.as !== 'class_teacher'}
				<a href="/grades?student={a.student_id}&subject={a.class_subject_id}" class="text-xs font-medium text-accent-dark hover:text-accent-darker">
					{m.alert_open()}
				</a>
			{/if}
			{#if a.seen}
				<span class="text-xs text-subtle">{m.alert_seen()}</span>
			{:else}
				<form method="POST" action="?/seenAlert" use:enhance>
					<input type="hidden" name="alert_id" value={a.id} />
					<button type="submit" class="inline-flex cursor-pointer items-center gap-1 rounded-md border border-ghost px-2 py-1 text-xs font-medium text-subtle transition hover:border-accent hover:text-accent-dark">
						<Icon name="check" class="size-3.5" /> {m.alert_mark_seen()}
					</button>
				</form>
			{/if}
		</div>
	</li>
{/snippet}

<section class="mt-4 rounded-xl border p-4 sm:p-5 {open.length ? 'border-warning/40 bg-warning/[0.04]' : 'border-line bg-white'}">
	<div class="flex items-center gap-2">
		<h2 class="text-base font-semibold">{m.alert_title()}</h2>
		{#if open.length}
			<span class="rounded-md bg-warning/20 px-1.5 text-xs font-semibold text-[#b4730f]">{open.length}</span>
		{/if}
	</div>
	<p class="text-xs text-subtle">{m.alert_hint()}</p>

	{#if open.length === 0}
		<p class="mt-3 rounded-lg bg-surface px-3 py-4 text-center text-sm text-subtle">{m.alert_none()}</p>
	{:else}
		<ul class="mt-2 divide-y divide-divider">
			{#each open as a (a.id)}
				{@render row(a)}
			{/each}
		</ul>
	{/if}

	{#if seen.length}
		<button type="button" onclick={() => (showSeen = !showSeen)} class="mt-2 cursor-pointer text-xs font-medium text-subtle hover:text-navy">
			{showSeen ? '▾' : '▸'} {m.alert_recently_seen({ n: seen.length })}
		</button>
		{#if showSeen}
			<ul class="divide-y divide-divider">
				{#each seen as a (a.id)}
					{@render row(a)}
				{/each}
			</ul>
		{/if}
	{/if}
</section>