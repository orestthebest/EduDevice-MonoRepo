<script>
	import { enhance } from '$app/forms';
	import Icon from '$lib/components/Icon.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import { m } from '$lib/paraglide/messages.js';

	let { data, form } = $props();

	let saving = $state(false);
	let password = $state('');
	let showPassword = $state(false);

	// Startpasswort erzeugen: 12 Zeichen ohne verwechselbare Zeichen (0/O, 1/l/I)
	function generatePassword() {
		const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789';
		const bytes = crypto.getRandomValues(new Uint32Array(12));
		password = Array.from(bytes, (b) => chars[b % chars.length]).join('');
		showPassword = true; // damit der Admin es sieht und weitergeben kann
	}

	const tabs = [
		{ role: 'lehrkraft', label: () => m.usr_tab_teachers() },
		{ role: 'schueler', label: () => m.usr_tab_students() }
	];
</script>

<svelte:head>
	<title>{m.nav_users()} · EduDevice</title>
</svelte:head>

<PageHeader title={m.nav_users()} subtitle={m.usr_subtitle()} />

<!-- Neues Konto -->
<section class="rounded-xl border border-line bg-white p-4 sm:p-5">
	<h2 class="text-base font-semibold">{m.usr_add()}</h2>

	<form method="POST" action="?/create" class="mt-3 grid gap-3 sm:grid-cols-2"
		use:enhance={() => {
			saving = true;
			return async ({ result, update }) => {
				await update(); // bei Erfolg wird das Formular geleert
				saving = false;
				if (result.type === 'success') {
					password = '';
					showPassword = false;
				}
			};
		}}>
		<div>
			<label for="u-first" class="label">{m.first_name()}</label>
			<input id="u-first" name="first_name" required maxlength="100" value={form?.values?.first_name ?? ''} class="input" />
		</div>
		<div>
			<label for="u-last" class="label">{m.last_name()}</label>
			<input id="u-last" name="last_name" required maxlength="100" value={form?.values?.last_name ?? ''} class="input" />
		</div>
		<div>
			<label for="u-username" class="label">{m.username()}</label>
			<input id="u-username" name="username" required minlength="3" maxlength="50" autocomplete="off"
				placeholder={m.username_placeholder()} value={form?.values?.username ?? ''} class="input" />
		</div>
		<div>
			<label for="u-email" class="label">{m.email()}</label>
			<input id="u-email" name="email" type="email" required maxlength="255" autocomplete="off"
				value={form?.values?.email ?? ''} class="input" />
		</div>

		<!-- Rolle: Lehrkraft ist Standard, weil sich SchülerInnen auch selbst registrieren können -->
		<fieldset class="sm:col-span-2">
			<legend class="label">{m.usr_role()}</legend>
			<div class="flex flex-wrap gap-2">
				{#each [['lehrkraft', m.role_teacher()], ['schueler', m.role_student()]] as [value, label] (value)}
					<label class="flex cursor-pointer items-center gap-2 rounded-lg border border-line px-3 py-1.5 text-sm transition has-checked:border-accent has-checked:bg-accent-light">
						<input type="radio" name="role" {value} checked={(form?.values?.role ?? 'lehrkraft') === value} class="text-accent" />
						{label}
					</label>
				{/each}
			</div>
		</fieldset>

		<!-- Startpasswort: selbst eintippen oder erzeugen lassen -->
		<div class="sm:col-span-2">
			<label for="u-password" class="label">{m.usr_start_password()}</label>
			<div class="flex gap-2">
				<input id="u-password" name="password" type={showPassword ? 'text' : 'password'} required minlength="8" maxlength="72"
					autocomplete="new-password" placeholder={m.password_placeholder()} bind:value={password} class="input flex-1 font-mono" />
				<button type="button" onclick={generatePassword}
					class="cursor-pointer rounded-lg border border-ghost px-3 text-sm font-medium transition hover:border-accent hover:text-accent-dark">
					{m.usr_generate()}
				</button>
			</div>
			<p class="mt-1 text-xs text-subtle">{m.usr_password_hint()}</p>
		</div>

		<div class="flex flex-wrap items-center gap-3 sm:col-span-2">
			<button type="submit" disabled={saving} class="btn-primary inline-flex w-auto items-center gap-1.5 px-5">
				<Icon name="plus" /> {m.usr_add()}
			</button>
			{#if form?.error}
				<p class="text-sm text-error">{form.error}</p>
			{:else if form?.created}
				<p class="text-sm text-success-dark">{m.usr_created({ name: form.created.name, username: form.created.username })}</p>
			{/if}
		</div>
	</form>
</section>

<!-- Bestehende Konten: Lehrkräfte / SchülerInnen -->
<section class="mt-4 rounded-xl border border-line bg-white p-4 sm:p-5">
	<div class="flex flex-wrap items-center gap-2">
		{#each tabs as t (t.role)}
			<a href="?role={t.role}" data-sveltekit-noscroll aria-current={data.role === t.role ? 'page' : undefined}
				class="rounded-lg px-3 py-1.5 text-sm font-medium transition
				{data.role === t.role ? 'bg-accent-light text-accent-dark' : 'text-subtle hover:bg-surface'}">
				{t.label()}
			</a>
		{/each}
		<span class="ml-auto text-xs text-subtle tabular-nums">{m.usr_count({ n: data.users.length })}</span>
	</div>

	{#if data.users.length === 0}
		<p class="mt-3 rounded-lg bg-surface px-3 py-4 text-center text-sm text-subtle">{m.usr_none()}</p>
	{:else}
		<ul class="mt-2 divide-y divide-divider">
			{#each data.users as u (u.id)}
				<li class="flex items-center gap-3 py-2">
					<span class="bg-brand-gradient grid size-8 shrink-0 place-items-center rounded-full text-xs font-semibold text-white">
						{((u.first_name[0] ?? '') + (u.last_name[0] ?? '')).toUpperCase()}
					</span>
					<span class="min-w-0 flex-1 truncate text-sm font-medium">{u.first_name} {u.last_name}</span>
					<span class="truncate text-xs text-subtle">{u.username}</span>
				</li>
			{/each}
		</ul>
	{/if}
</section>
