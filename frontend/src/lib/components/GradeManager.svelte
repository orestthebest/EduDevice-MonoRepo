<script>
	// Noten einer Person verwalten (Lehrkraft): eintragen, ändern, löschen.
	// Nur Noten aus den eigenen Fächern (liefert die API so). Jede Änderung wird
	// festgehalten; SchülerInnen sehen sie, wenn die Note schon über eine Stunde stand.
	import { enhance } from '$app/forms';
	import { page } from '$app/state';
	import Icon from '$lib/components/Icon.svelte';
	import { CATEGORIES, WHOLE_ONLY, categoryLabel, fmtGrade, shortDate } from '$lib/grades.js';
	import { m } from '$lib/paraglide/messages.js';

	let { manage, form } = $props();

	let editing = $state(null); // id der Note, die gerade geändert wird
	let confirming = $state(null); // id der Note, bei der "Wirklich löschen?" steht
	let addCategory = $state('mini_test');
	let editCategory = $state(''); // Art der Note, die gerade geändert wird

	const today = new Date().toISOString().slice(0, 10);
	// Formulare schicken an dieselbe Seite (student, subject bleiben in der Adresse)
	const query = $derived(page.url.searchParams.toString());
	const nameOf = $derived(Object.fromEntries(manage.subjects.map((s) => [s.id, s.subject_name])));

	// Noten nach Fach, neueste zuerst
	const bySubject = $derived.by(() => {
		const groups = new Map();
		for (const g of [...manage.grades].sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id)) {
			if (!groups.has(g.class_subject_id)) groups.set(g.class_subject_id, []);
			groups.get(g.class_subject_id).push(g);
		}
		return [...groups];
	});

	const step = (category) => (WHOLE_ONLY.includes(category) ? 1 : 0.5);

	// nach dem Speichern: Bearbeiten/Bestätigen schließen, Seite neu laden
	const done = () => async ({ update }) => {
		await update();
		editing = null;
		confirming = null;
	};

	// Neue Note: Fach, Art, Gewichtung und Datum bleiben für die nächste stehen, nur die Note wird leer
	const added = () => async ({ formElement, result, update }) => {
		await update({ reset: false });
		if (result.type === 'success') formElement.querySelector('[name=value]').value = '';
	};
</script>

<section class="mb-4 rounded-xl border border-line bg-white p-4 sm:p-5">
	<h2 class="text-base font-semibold">{m.gm_title()}</h2>
	<p class="mt-0.5 text-xs text-subtle">{m.gm_hint()}</p>

	<!-- Neue Note -->
	{#if manage.subjects.length}
		<form
			method="POST"
			action="?{query}&/addGrade"
			use:enhance={added}
			class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-[1.4fr_1.2fr_5rem_5rem_9.5rem_auto] sm:items-end"
		>
			<label class="col-span-2 text-sm sm:col-span-1">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.gm_subject()}</span>
				<select name="class_subject_id" class="input" value={manage.subjectId ?? manage.subjects[0].id}>
					{#each manage.subjects as s (s.id)}
						<option value={s.id}>{s.subject_name} · {s.class_name}</option>
					{/each}
				</select>
			</label>
			<label class="col-span-2 text-sm sm:col-span-1">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.ge_category()}</span>
				<select name="category" bind:value={addCategory} class="input">
					{#each CATEGORIES as c (c)}
						<option value={c}>{categoryLabel(c)}</option>
					{/each}
				</select>
			</label>
			<label class="text-sm">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.ge_grade()}</span>
				<input name="value" type="number" min="4" max="10" step={step(addCategory)} required class="input" />
			</label>
			<label class="text-sm">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.ge_weight()}</span>
				<input name="weight" type="number" min="0.25" step="0.25" value="1" class="input" />
			</label>
			<label class="text-sm">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.ge_date()}</span>
				<input name="date" type="date" value={today} class="input" />
			</label>
			<button type="submit" class="btn-primary inline-flex items-center justify-center gap-1.5 sm:w-auto">
				<Icon name="plus" class="size-4" />{m.gm_add()}
			</button>
		</form>
	{:else}
		<p class="mt-3 rounded-lg bg-surface px-3 py-3 text-sm text-subtle">{m.gm_no_subject()}</p>
	{/if}

	{#if form?.manageError}
		<p class="mt-3 text-sm text-error">{form.manageError}</p>
	{:else if form?.manageDone}
		<p class="mt-3 text-sm text-success-dark">
			{form.manageDone === 'added' ? m.gm_added() : form.manageDone === 'updated' ? m.gm_updated() : m.gm_deleted()}
		</p>
	{/if}

	<!-- Vorhandene Noten -->
	{#if bySubject.length === 0}
		<p class="mt-4 text-sm text-subtle">{m.gm_none()}</p>
	{/if}
	{#each bySubject as [csId, grades] (csId)}
		<h3 class="mt-5 text-sm font-semibold">{nameOf[csId] ?? ''}</h3>
		<ul class="mt-1 divide-y divide-divider">
			{#each grades as g (g.id)}
				<li class="py-2">
					{#if editing === g.id}
						<!-- Ändern -->
						<form
							method="POST"
							action="?{query}&/editGrade"
							use:enhance={done}
							class="grid grid-cols-2 gap-2 sm:grid-cols-[1.2fr_5rem_5rem_9.5rem_auto_auto] sm:items-center"
						>
							<input type="hidden" name="grade_id" value={g.id} />
							<select name="category" bind:value={editCategory} class="input col-span-2 sm:col-span-1">
								{#each CATEGORIES as c (c)}
									<option value={c}>{categoryLabel(c)}</option>
								{/each}
							</select>
							<input name="value" type="number" min="4" max="10" step={step(editCategory)} value={g.value} required class="input" aria-label={m.ge_grade()} />
							<input name="weight" type="number" min="0.25" step="0.25" value={g.weight} class="input" aria-label={m.ge_weight()} />
							<input name="date" type="date" value={g.date} class="input" aria-label={m.ge_date()} />
							<button type="submit" class="btn-primary sm:w-auto">{m.save()}</button>
							<button type="button" onclick={() => (editing = null)} class="cursor-pointer rounded-lg px-3 py-2 text-sm text-subtle hover:bg-surface">
								{m.cancel()}
							</button>
						</form>
					{:else}
						<div class="flex items-center gap-3">
							<span class="grid size-9 shrink-0 place-items-center rounded-lg bg-surface font-heading font-bold tabular-nums">
								{fmtGrade(g.value, 1)}
							</span>
							<p class="min-w-0 flex-1 truncate text-sm">
								{categoryLabel(g.category)}
								<span class="text-xs text-subtle">
									· {shortDate(g.date)}{g.weight !== 1 ? ` · ${m.grades_weight({ w: g.weight })}` : ''}
								</span>
							</p>
							{#if confirming === g.id}
								<!-- zweiter Klick zum Löschen, damit nichts aus Versehen weg ist -->
								<form method="POST" action="?{query}&/deleteGrade" use:enhance={done} class="flex items-center gap-2">
									<input type="hidden" name="grade_id" value={g.id} />
									<span class="text-xs text-error">{m.gm_confirm()}</span>
									<button type="submit" class="cursor-pointer rounded-md bg-error px-2.5 py-1 text-xs font-semibold text-white">{m.delete()}</button>
									<button type="button" onclick={() => (confirming = null)} class="cursor-pointer rounded-md px-2 py-1 text-xs text-subtle hover:bg-surface">
										{m.cancel()}
									</button>
								</form>
							{:else}
								<button type="button" onclick={() => ((editing = g.id), (editCategory = g.category), (confirming = null))} aria-label={m.edit()} class="cursor-pointer rounded-md p-1.5 text-subtle hover:bg-surface hover:text-navy">
									<Icon name="pencil" class="size-4" />
								</button>
								<button type="button" onclick={() => (confirming = g.id)} aria-label={m.delete()} class="cursor-pointer rounded-md p-1.5 text-subtle hover:bg-surface hover:text-error">
									<Icon name="trash" class="size-4" />
								</button>
							{/if}
						</div>
					{/if}
				</li>
			{/each}
		</ul>
	{/each}
</section>