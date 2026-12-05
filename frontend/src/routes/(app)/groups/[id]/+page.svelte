<script>
	import { enhance } from '$app/forms';
	import { SvelteSet } from 'svelte/reactivity';
	import Icon from '$lib/components/Icon.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import { m } from '$lib/paraglide/messages.js';

	let { data, form } = $props();

	// Angehakte SchülerInnen (IDs). Startet mit den aktuellen Mitgliedern, nach dem Speichern neu geladen.
	const selected = new SvelteSet();
	let dirty = $state(false); // ungespeicherte Änderungen?
	let saving = $state(false);
	let query = $state('');

	$effect.pre(() => {
		selected.clear();
		for (const id of data.memberIds) selected.add(id);
		dirty = false;
	});

	// Suche nach Vor-/Nachname oder Benutzername
	const matches = (s) =>
		`${s.first_name} ${s.last_name} ${s.username}`.toLowerCase().includes(query.trim().toLowerCase());

	function toggle(id) {
		if (selected.has(id)) selected.delete(id);
		else selected.add(id);
		dirty = true;
	}

	// "Alle" / "Keine" für die gerade sichtbaren SchülerInnen einer Klasse
	function toggleClass(students) {
		const allIn = students.every((s) => selected.has(s.id));
		for (const s of students) {
			if (allIn) selected.delete(s.id);
			else selected.add(s.id);
		}
		dirty = true;
	}

	const anyVisible = $derived(data.classes.some((c) => c.students.some(matches)));
</script>

<svelte:head>
	<title>{data.group.name} · {m.nav_groups()} · EduDevice</title>
</svelte:head>

<a href="/groups" class="mb-2 inline-flex items-center gap-1 text-sm font-medium text-subtle transition hover:text-navy">
	<Icon name="back" class="size-3.5" /> {m.grp_back()}
</a>
<PageHeader title={m.grp_members_of({ name: data.group.name })} subtitle={m.grp_members_subtitle()} />

<form method="POST" action="?/save"
	use:enhance={() => {
		saving = true;
		return async ({ update }) => {
			await update({ reset: false });
			saving = false;
		};
	}}>
	<!-- Die angehakten IDs gehen als versteckte Felder mit (die Checkboxen selbst haben keinen Namen) -->
	{#each [...selected] as id (id)}
		<input type="hidden" name="student_id" value={id} />
	{/each}

	<!-- Leiste: Suche, Anzahl, Speichern (bleibt beim Scrollen oben) -->
	<div class="sticky top-0 z-10 -mx-1 mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white/95 p-3 backdrop-blur">
		<input type="search" bind:value={query} placeholder={m.grp_search()} aria-label={m.grp_search()} class="input min-w-40 flex-1 sm:max-w-xs" />
		<span class="text-sm text-subtle tabular-nums">{m.grp_selected({ n: selected.size })}</span>
		{#if dirty}
			<span class="text-xs font-medium text-[#b4730f]">{m.grp_unsaved()}</span>
		{:else if form?.saved}
			<span class="text-xs font-medium text-success-dark">{m.grp_saved()}</span>
		{/if}
		<button type="submit" disabled={saving || !dirty} class="btn-primary ml-auto w-auto px-5 disabled:opacity-50">{m.save()}</button>
	</div>

	{#if form?.error}
		<p class="mb-4 rounded-lg border border-error/30 bg-error/10 px-3 py-2 text-sm text-error">{form.error}</p>
	{/if}

	{#if !anyVisible}
		<p class="rounded-lg bg-surface px-3 py-4 text-center text-sm text-subtle">{m.grp_no_match()}</p>
	{/if}

	<!-- Eine Karte pro Klasse -->
	<div class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
		{#each data.classes as c (c.id)}
			{@const visible = c.students.filter(matches)}
			{@const inGroup = c.students.filter((s) => selected.has(s.id)).length}
			{#if visible.length}
				<section class="rounded-xl border border-line bg-white p-4">
					<div class="mb-2 flex items-center gap-2">
						<h2 class="flex-1 text-sm font-semibold">{c.name}</h2>
						<span class="text-xs text-subtle tabular-nums">{inGroup}/{c.students.length}</span>
						<button type="button" onclick={() => toggleClass(visible)}
							class="cursor-pointer rounded-md border border-ghost px-2 py-0.5 text-xs font-medium text-subtle transition hover:border-accent hover:text-accent-dark">
							{visible.every((s) => selected.has(s.id)) ? m.grp_select_none() : m.grp_select_all()}
						</button>
					</div>
					<ul class="space-y-0.5">
						{#each visible as s (s.id)}
							<li>
								<label class="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm transition hover:bg-surface">
									<input type="checkbox" checked={selected.has(s.id)} onchange={() => toggle(s.id)}
										class="size-4 rounded border-input text-accent" />
									<span class="min-w-0 flex-1 truncate">{s.first_name} {s.last_name}</span>
									{#if s.username}<span class="truncate text-xs text-subtle">{s.username}</span>{/if}
								</label>
							</li>
						{/each}
					</ul>
				</section>
			{/if}
		{/each}
	</div>
</form>
