<script>
	import { enhance } from '$app/forms';
	import Icon from '$lib/components/Icon.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import { m } from '$lib/paraglide/messages.js';

	let { data, form } = $props();

	let editingId = $state(null); // Gruppe, die gerade umbenannt wird
	let busy = $state(false);

	// Für alle Formulare: während des Speicherns sperren, danach Bearbeiten beenden
	function submit() {
		busy = true;
		return async ({ result, update }) => {
			await update();
			busy = false;
			if (result.type === 'success') editingId = null;
		};
	}
</script>

<svelte:head>
	<title>{m.nav_groups()} · EduDevice</title>
</svelte:head>

<PageHeader title={m.nav_groups()} subtitle={m.grp_subtitle()} />

<!-- Neue Gruppe -->
<section class="rounded-xl border border-line bg-white p-4 sm:p-5">
	<h2 class="text-base font-semibold">{m.grp_add()}</h2>
	<form method="POST" action="?/create" use:enhance={submit} class="mt-3 flex flex-col gap-3 sm:flex-row sm:items-end">
		<div class="flex-1">
			<label for="group-name" class="label">{m.grp_name()}</label>
			<input id="group-name" name="name" maxlength="50" required class="input" placeholder={m.grp_name_placeholder()} />
		</div>
		<button type="submit" class="btn-primary inline-flex items-center justify-center gap-1.5 sm:w-auto sm:px-5" disabled={busy}>
			<Icon name="plus" /> {m.grp_add()}
		</button>
	</form>
	{#if form?.error}
		<p class="mt-3 rounded-lg border border-error/30 bg-error/10 px-3 py-2 text-sm text-error">{form.error}</p>
	{/if}
</section>

<!-- Alle Gruppen -->
<section class="mt-4 rounded-xl border border-line bg-white p-4 sm:p-5">
	<h2 class="text-base font-semibold">{m.grp_all({ n: data.groups.length })}</h2>

	{#if form?.listError}
		<p class="mt-3 rounded-lg border border-error/30 bg-error/10 px-3 py-2 text-sm text-error">{form.listError}</p>
	{/if}

	{#if data.groups.length === 0}
		<p class="mt-3 rounded-lg bg-surface px-3 py-4 text-center text-sm text-subtle">{m.grp_none()}</p>
	{:else}
		<ul class="mt-1 divide-y divide-divider">
			{#each data.groups as g (g.id)}
				<li class="py-2">
					{#if editingId === g.id}
						<!-- Umbenennen direkt in der Zeile -->
						<form method="POST" action="?/update" use:enhance={submit} class="flex flex-wrap items-center gap-2">
							<input type="hidden" name="id" value={g.id} />
							<input name="name" value={g.name} maxlength="50" required aria-label={m.grp_name()} class="input min-w-32 flex-1" />
							<button type="submit" disabled={busy}
								class="cursor-pointer rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white transition hover:bg-accent-dark disabled:opacity-40">
								{m.save()}
							</button>
							<button type="button" onclick={() => (editingId = null)}
								class="cursor-pointer rounded-lg border border-ghost px-3 py-2 text-sm font-medium transition hover:border-accent">
								{m.cancel()}
							</button>
						</form>
					{:else}
						<div class="flex items-center gap-3">
							<span class="grid size-8 shrink-0 place-items-center rounded-lg bg-surface text-navy">
								<Icon name="tag" />
							</span>
							<span class="min-w-0 flex-1 truncate text-sm font-medium">{g.name}</span>
							<!-- Mitglieder bearbeiten: eigene Seite mit allen Klassen -->
							<a href="/groups/{g.id}" title={m.grp_members_of({ name: g.name })}
								class="inline-flex items-center gap-1.5 rounded-md border border-ghost px-2 py-1 text-xs font-medium text-subtle transition hover:border-accent hover:text-accent-dark">
								<Icon name="users" class="size-3.5" />
								{g.member_count === 1 ? m.grp_member_one() : m.grp_member_count({ n: g.member_count })}
							</a>
							<button type="button" onclick={() => (editingId = g.id)} aria-label={m.grp_edit({ name: g.name })} title={m.grp_edit({ name: g.name })}
								class="grid size-7 cursor-pointer place-items-center rounded-md border border-ghost text-subtle transition hover:border-accent hover:text-accent-dark">
								<Icon name="pencil" class="size-3.5" />
							</button>
							<form method="POST" action="?/delete" use:enhance={submit}>
								<input type="hidden" name="id" value={g.id} />
								<button type="submit" disabled={busy} aria-label={m.grp_delete({ name: g.name })} title={m.grp_delete({ name: g.name })}
									class="grid size-7 cursor-pointer place-items-center rounded-md border border-ghost text-subtle transition hover:border-error hover:text-error">
									<Icon name="trash" class="size-3.5" />
								</button>
							</form>
						</div>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</section>
