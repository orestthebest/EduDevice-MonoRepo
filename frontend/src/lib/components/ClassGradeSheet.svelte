<script>
	// Klassenliste: eine Prüfung für alle SchülerInnen eines Fachs auf einmal.
	// Art, Gewichtung und Datum gelten für alle; leere Felder werden übersprungen.
	// Bei der Schularbeit kann man Prozent eintippen, gespeichert wird die Note.
	import { enhance } from '$app/forms';
	import { CATEGORIES, WHOLE_ONLY, categoryLabel, gradeFromPercent, parseNumber } from '$lib/grades.js';
	import { m } from '$lib/paraglide/messages.js';

	let { students, form } = $props();

	let category = $state('schularbeit');
	let mode = $state('percent'); // nur bei der Schularbeit: 'percent' oder 'grade'
	let values = $state({}); // student_id -> eingetippter Text
	let saving = $state(false);

	const today = new Date().toISOString().slice(0, 10);
	const usePercent = $derived(category === 'schularbeit' && mode === 'percent');
	const sorted = $derived([...students].sort((a, b) => a.last_name.localeCompare(b.last_name)));
	const filled = $derived(Object.values(values).filter((v) => `${v ?? ''}`.trim() !== '').length);

	// Note, die aus den eingetippten Prozent wird (nur zum Anzeigen, rechnen tut auch der Server)
	function preview(text) {
		const p = parseNumber(text);
		return p >= 0 && p <= 100 ? gradeFromPercent(p) : null;
	}
</script>

<section class="rounded-xl border border-line bg-white p-4 sm:p-5">
	<h2 class="text-base font-semibold">{m.ge_title()}</h2>
	<p class="mt-0.5 text-xs text-subtle">{m.ge_hint()}</p>

	<form
		method="POST"
		action="?/addGrades"
		use:enhance={() => {
			saving = true;
			return async ({ result, update }) => {
				// Art, Gewichtung, Datum bleiben stehen; nur die Noten werden geleert
				await update({ reset: false });
				if (result.type === 'success') values = {};
				saving = false;
			};
		}}
	>
		<!-- Gilt für alle -->
		<div class="mt-4 grid gap-3 sm:grid-cols-[1fr_auto_6rem_10rem]">
			<label class="text-sm">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.ge_category()}</span>
				<select name="category" bind:value={category} class="input w-full">
					{#each CATEGORIES as c (c)}
						<option value={c}>{categoryLabel(c)}</option>
					{/each}
				</select>
			</label>

			{#if category === 'schularbeit'}
				<fieldset class="text-sm">
					<legend class="mb-1 block text-xs font-medium text-subtle">{m.ge_enter_as()}</legend>
					<div class="flex rounded-lg border border-line p-0.5">
						{#each [['percent', m.ge_percent()], ['grade', m.ge_grade()]] as [key, label] (key)}
							<label
								class="cursor-pointer rounded-md px-3 py-1.5 text-sm {mode === key
									? 'bg-accent-light font-semibold text-accent-dark'
									: 'text-subtle'}"
							>
								<input type="radio" name="mode" value={key} bind:group={mode} class="sr-only" />
								{label}
							</label>
						{/each}
					</div>
				</fieldset>
			{:else}
				<span class="hidden sm:block"></span>
			{/if}

			<label class="text-sm">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.ge_weight()}</span>
				<input name="weight" type="number" min="0.25" step="0.25" value="1" class="input w-full" />
			</label>

			<label class="text-sm">
				<span class="mb-1 block text-xs font-medium text-subtle">{m.ge_date()}</span>
				<input name="date" type="date" value={today} class="input w-full" />
			</label>
		</div>

		<p class="mt-2 text-xs text-subtle">
			{usePercent ? m.ge_scale() : WHOLE_ONLY.includes(category) ? m.ge_whole_only() : m.ge_half_steps()}
		</p>

		<!-- Eine Zeile pro SchülerIn -->
		<ul class="mt-3 divide-y divide-divider rounded-lg border border-line">
			{#each sorted as st (st.id)}
				<li class="flex items-center gap-3 px-3 py-2">
					<label for="v_{st.id}" class="min-w-0 flex-1 truncate text-sm">
						{st.last_name} {st.first_name}
					</label>
					<input
						id="v_{st.id}"
						name="v_{st.id}"
						bind:value={values[st.id]}
						inputmode="decimal"
						autocomplete="off"
						placeholder={usePercent ? '%' : '–'}
						class="input w-20 text-right tabular-nums"
					/>
					{#if usePercent}
						<!-- was daraus wird -->
						<span class="w-10 text-sm font-semibold tabular-nums">
							{#if preview(values[st.id]) != null}= {preview(values[st.id])}{/if}
						</span>
					{/if}
				</li>
			{/each}
		</ul>

		<div class="mt-3 flex flex-wrap items-center justify-between gap-3">
			<p class="text-xs text-subtle">{m.ge_filled({ n: filled, total: students.length })}</p>
			<div class="flex items-center gap-3">
				{#if form?.gradeError}
					<p class="text-sm text-error">{form.gradeError}</p>
				{:else if form?.gradesSaved}
					<p class="text-sm text-success-dark">{m.ge_saved({ n: form.gradesSaved })}</p>
				{/if}
				<button type="submit" class="btn-primary w-auto" disabled={saving || filled === 0}>{m.ge_save()}</button>
			</div>
		</div>
	</form>
</section>