// build_5b_demo.mjs - builds the real 5B timetable through the REST API (for the 14.12 demo).
// Same as build_5b_demo.py, for Node (no install needed). VPN on, then:
//   cd dsp/src
//   node build_5b_demo.mjs
// Reads dsp/data/demo_5ab/teachers.csv, subjects.csv, timetable.csv (only the 5B rows):
//   1. teacher accounts (username = abbreviation, e.g. "opp"), one password for all
//   2. orest.bashi (MED), jorik.kuci (SYT), gridi.bushati (NWTK) into class 5B and their group
//   3. rooms and the 5B subjects (logged in as the teacher, like the app requires) + colors
//   4. the timetable
// Nothing is deleted; existing accounts, rooms, subjects and lessons are reused. Safe to run again.
// Two teachers for one subject in Untis -> the one with more periods (like seed_demo_5ab.py).
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DATA = path.join(HERE, '..', 'data', 'demo_5ab');
const FRONTEND_ENV = path.join(HERE, '..', '..', 'frontend', '.env');
const CLASS = '5B';
const DEMO_DOMAIN = 'demo.edudevice.local'; // no real mail goes out
const STUDENTS = [ // username, first name, last name, group
	['orest.bashi', 'Orest', 'Bashi', 'MED'],
	['jorik.kuci', 'Jorik', 'Kuci', 'SYT'],
	['gridi.bushati', 'Gridi', 'Bushati', 'NWTK']
];
const GROUP_ALIASES = { N: 'NWTK', S: 'SYT', W: 'MED' };
const LOGIN_PAUSE = 7000; // the API allows 10 logins per minute
const DAYS = ['Mo', 'Di', 'Mi', 'Do', 'Fr'];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// --- API ---------------------------------------------------------------------------
function apiUrl() {
	if (process.argv[2]) return process.argv[2].replace(/\/+$/, '');
	if (fs.existsSync(FRONTEND_ENV)) {
		for (const line of fs.readFileSync(FRONTEND_ENV, 'utf8').split(/\r?\n/)) {
			if (line.trim().startsWith('API_URL=')) return line.split('=').slice(1).join('=').trim().replace(/^["']|["']$/g, '').replace(/\/+$/, '');
		}
	}
	console.error('No API_URL in frontend/.env - start it like: node build_5b_demo.mjs http://<server>:8000');
	process.exit(1);
}
const BASE = apiUrl();

async function call(method, p, token = null, body = undefined, form = undefined) {
	const headers = {};
	let data;
	if (token) headers.Authorization = `Bearer ${token}`;
	if (body !== undefined) { headers['Content-Type'] = 'application/json'; data = JSON.stringify(body); }
	else if (form !== undefined) { headers['Content-Type'] = 'application/x-www-form-urlencoded'; data = new URLSearchParams(form).toString(); }
	let res;
	try {
		res = await fetch(BASE + p, { method, headers, body: data, signal: AbortSignal.timeout(30000) });
	} catch (e) {
		console.error(`API not reachable at ${BASE} (${e.cause?.code ?? e.message}) - is the VPN on?`);
		process.exit(1);
	}
	const text = await res.text();
	let json = null;
	try { json = text ? JSON.parse(text) : null; } catch { json = { detail: text }; }
	return [res.status, json];
}
const detail = (r) => (typeof r?.detail === 'string' ? r.detail : JSON.stringify(r?.detail ?? r));

async function login(username, password) {
	const [status, res] = await call('POST', '/auth/login', null, undefined, { username, password });
	if (status === 429) { console.log('  login limit reached, waiting 60 s ...'); await sleep(60000); return login(username, password); }
	return status === 200 ? res.access_token : null;
}

// --- input (password hidden) ----------------------------------------------------------
function ask(question, hidden = false) {
	return new Promise((resolve) => {
		const rl = readline.createInterface({ input: process.stdin, output: process.stdout, terminal: true });
		if (hidden) rl._writeToOutput = (s) => { if (s.includes(question)) rl.output.write(question); };
		rl.question(question, (answer) => { rl.close(); if (hidden) process.stdout.write('\n'); resolve(answer.trim()); });
	});
}

// --- CSV --------------------------------------------------------------------------------
function readCsv(name) {
	const file = path.join(DATA, name);
	if (!fs.existsSync(file)) { console.error(`missing file: ${file}`); process.exit(1); }
	const lines = fs.readFileSync(file, 'utf8').replace(/^﻿/, '').split(/\r?\n/).filter((l) => l.trim());
	const sep = (lines[0].match(/;/g) || []).length > (lines[0].match(/,/g) || []).length ? ';' : ',';
	const header = lines[0].split(sep).map((h) => h.trim().toLowerCase());
	return lines.slice(1).map((l) => Object.fromEntries(l.split(sep).map((v, i) => [header[i], (v ?? '').trim()])));
}

function subjectsOfClass() {
	const rows = readCsv('timetable.csv').filter((r) => r.class.toUpperCase() === CLASS);
	const periods = new Map(); // "SUBJ|GROUP" -> Map(teacher -> Set("Mo|1"))
	const rooms = new Map();   // "SUBJ|GROUP|Mo|1" -> room
	for (const r of rows) {
		const g = GROUP_ALIASES[r.group.toUpperCase()] ?? r.group.toUpperCase();
		const key = `${r.subject.toUpperCase()}|${g}`;
		if (!periods.has(key)) periods.set(key, new Map());
		const byT = periods.get(key);
		const t = r.teacher.toUpperCase();
		if (!byT.has(t)) byT.set(t, new Set());
		byT.get(t).add(`${r.weekday}|${r.period}`);
		rooms.set(`${key}|${r.weekday}|${r.period}`, r.room);
	}
	const plan = new Map();
	for (const [key, byT] of periods) {
		let teacher = null, best = -1;
		for (const [t, set] of byT) if (set.size > best) { teacher = t; best = set.size; } // tie: first in the CSV
		if (byT.size > 1) {
			const counts = Object.fromEntries([...byT].map(([t, s]) => [t, s.size]));
			console.log(`  note: ${key.split('|')[0]} ${key.split('|')[1] || 'whole class'} has ${JSON.stringify(counts)} in Untis -> all periods to ${teacher}`);
		}
		const slots = [...new Set([...byT.values()].flatMap((s) => [...s]))]
			.map((s) => { const [d, p] = s.split('|'); return [d, Number(p)]; })
			.sort((a, b) => DAYS.indexOf(a[0]) - DAYS.indexOf(b[0]) || a[1] - b[1]);
		const blocks = []; // [day, from, to, room]
		for (const [d, p] of slots) {
			const room = rooms.get(`${key}|${d}|${p}`);
			const last = blocks[blocks.length - 1];
			if (last && last[0] === d && last[2] === p - 1 && last[3] === room) last[2] = p;
			else blocks.push([d, p, p, room]);
		}
		const [subj, group] = key.split('|');
		plan.set(key, { subj, group, teacher, blocks, merged: byT.size > 1 });
	}
	// Merged subjects (two teachers in Untis) go last: if their one teacher is busy elsewhere,
	// only they lose that block - never a subject that is exactly as in Untis.
	return [...plan.values()].sort((a, b) => a.merged - b.merged || (a.subj + a.group).localeCompare(b.subj + b.group));
}

// --- main -------------------------------------------------------------------------------
async function main() {
	console.log(`API: ${BASE}`);
	const teachersCsv = Object.fromEntries(readCsv('teachers.csv').map((r) => [r.abbreviation.toUpperCase(), r]));
	const subjCsv = readCsv('subjects.csv');
	const colors = Object.fromEntries(subjCsv.map((r) => [r.abbreviation.toUpperCase(), (r.color || '').toLowerCase() || null]));
	const names = Object.fromEntries(subjCsv.map((r) => [r.abbreviation.toUpperCase(), r.full_name || r.abbreviation]));
	const plan = subjectsOfClass();

	const adminUser = await ask('admin username: ');
	const admin = await login(adminUser, await ask('admin password: ', true));
	if (!admin) { console.error('admin login failed'); process.exit(1); }
	const pw = await ask('password for ALL new teacher + student accounts (min. 8): ', true);
	if (pw.length < 8 || pw !== (await ask('again: ', true))) { console.error('too short or not the same'); process.exit(1); }

	// 1. class 5B
	const [, classes] = await call('GET', '/classes', admin);
	const cls = classes.find((c) => c.name.toUpperCase() === CLASS);
	if (!cls) { console.error(`class ${CLASS} not found`); process.exit(1); }
	const cid = cls.id;

	// 2. teachers
	console.log('\nTeachers');
	const [, existing] = await call('GET', '/users?role=lehrkraft', admin);
	const teacherUser = {};
	for (const abbr of [...new Set(plan.map((s) => s.teacher))].sort()) {
		const t = teachersCsv[abbr] ?? {};
		const first = t.first_name || abbr, last = t.last_name || abbr;
		const found = existing.find((u) => u.username.toLowerCase() === abbr.toLowerCase())
			?? existing.find((u) => u.first_name.toLowerCase() === first.toLowerCase() && u.last_name.toLowerCase() === last.toLowerCase());
		if (found) { teacherUser[abbr] = found.username; console.log(`  ${abbr}: exists as '${found.username}'`); continue; }
		const [status, res] = await call('POST', '/users', admin, {
			first_name: first, last_name: last, username: abbr.toLowerCase(),
			email: `${abbr.toLowerCase()}@${DEMO_DOMAIN}`, password: pw, role: 'lehrkraft' });
		if (status === 201) { teacherUser[abbr] = abbr.toLowerCase(); console.log(`  ${abbr}: created (${first} ${last})`); }
		else console.log(`  ${abbr}: NOT created - ${detail(res)}`);
	}

	// 3. our three students
	console.log('\nStudents');
	const [, allStudents] = await call('GET', '/users?role=schueler', admin);
	const [, inClass] = await call('GET', `/classes/${cid}/students`, admin);
	const inClassIds = new Set(inClass.map((s) => s.id));
	const [, groups] = await call('GET', '/groups', admin);
	const groupId = Object.fromEntries(groups.map((g) => [g.name.toUpperCase(), g.id]));
	for (const [username, first, last, group] of STUDENTS) {
		let u = allStudents.find((s) => s.username.toLowerCase() === username);
		if (!u) {
			const [status, res] = await call('POST', '/users', admin, {
				first_name: first, last_name: last, username, email: `${username}@${DEMO_DOMAIN}`, password: pw, role: 'schueler' });
			if (status !== 201) { console.log(`  ${username}: NOT created - ${detail(res)}`); continue; }
			u = res; console.log(`  ${username}: created`);
		}
		if (!inClassIds.has(u.id)) {
			const [status, res] = await call('POST', `/classes/${cid}/students`, admin, { student_id: u.id });
			console.log(status < 300 ? `  ${username}: added to ${CLASS}` : `  ${username}: NOT added to ${CLASS} - ${detail(res)}`);
		}
		if (!(group in groupId)) {
			const [status, res] = await call('POST', '/groups', admin, { name: group });
			if (status !== 201) { console.log(`  group ${group}: NOT created - ${detail(res)}`); continue; }
			groupId[group] = res.id; console.log(`  group ${group}: created`);
		}
		const [, members] = await call('GET', `/groups/${groupId[group]}/members`, admin);
		const ids = new Set(members.map((m) => m.student_id));
		if (ids.has(u.id)) { console.log(`  ${username}: already in group ${group}`); continue; }
		const [status, res] = await call('PUT', `/groups/${groupId[group]}/members`, admin, { student_ids: [...ids, u.id].sort((a, b) => a - b) });
		console.log(status < 300 ? `  ${username}: in group ${group}` : `  ${username}: NOT in group ${group} - ${detail(res)}`);
	}

	// 4. rooms
	console.log('\nRooms');
	const [, rooms] = await call('GET', '/rooms', admin);
	const roomId = Object.fromEntries(rooms.map((r) => [r.name.toUpperCase(), r.id]));
	for (const room of [...new Set(plan.flatMap((s) => s.blocks.map((b) => b[3])).filter(Boolean))].sort()) {
		if (room.toUpperCase() in roomId) continue;
		const [status, res] = await call('POST', '/rooms', admin, { name: room });
		if (status === 201) { roomId[room.toUpperCase()] = res.id; console.log(`  ${room}: created`); }
		else console.log(`  ${room}: NOT created - ${detail(res)}`);
	}

	// 5. subjects (as the teacher) + colors
	console.log('\nSubjects');
	const [, allSubjects] = await call('GET', '/subjects', admin);
	const classSubjects = allSubjects.filter((s) => s.class_name === CLASS || (s.class_names || []).includes(CLASS));
	const tokens = {};
	const csId = {};
	for (const s of plan) {
		const label = s.subj + (s.group ? ` · ${s.group}` : '');
		const gid = s.group ? groupId[s.group] : null;
		if (s.group && gid == null) { console.log(`  ${label}: group ${s.group} missing - skipped`); continue; }
		const uname = teacherUser[s.teacher];
		let match = classSubjects.find((x) => x.subject_name.toUpperCase() === names[s.subj].toUpperCase() && (x.group_id ?? null) === gid);
		if (!match && uname) { // e.g. existing "Deutsch" by Pannagger = D
			const lastName = (teachersCsv[s.teacher]?.last_name || '#').toLowerCase();
			match = classSubjects.find((x) => (x.group_id ?? null) === gid && x.teacher_name.toLowerCase().endsWith(lastName)
				&& x.subject_name.toUpperCase().startsWith(s.subj[0]));
		}
		if (match) { console.log(`  ${label}: exists as '${match.subject_name}'`); }
		else if (!uname) { console.log(`  ${label}: teacher ${s.teacher} has no account - skipped`); continue; }
		else {
			if (!(uname in tokens)) {
				await sleep(LOGIN_PAUSE);
				let tok = await login(uname, pw);
				if (!tok) {
					const other = await ask(`  password of existing teacher '${uname}' (Enter = skip): `, true);
					tok = other ? await login(uname, other) : null;
				}
				tokens[uname] = tok;
			}
			if (!tokens[uname]) { console.log(`  ${label}: can't log in as ${uname} - skipped`); continue; }
			const [status, res] = await call('POST', '/subjects', tokens[uname], { class_id: cid, name: names[s.subj], group_id: gid });
			if (status !== 201) { console.log(`  ${label}: NOT created - ${detail(res)}`); continue; }
			match = res; console.log(`  ${label}: created (${s.teacher})`);
		}
		csId[label] = match.id;
		if (colors[s.subj] && (match.color || '').toLowerCase() !== colors[s.subj]) {
			await call('PATCH', `/subjects/${match.id}`, admin, { color: colors[s.subj] });
		}
	}

	// 6. timetable
	console.log('\nTimetable');
	const [, current] = await call('GET', `/timetable/class/${cid}`, admin);
	const have = new Set(current.map((r) => `${r.class_subject_id}|${r.weekday}|${r.period}`));
	let made = 0, skipped = 0, failed = 0;
	for (const s of plan) {
		const label = s.subj + (s.group ? ` · ${s.group}` : '');
		const id = csId[label];
		if (!id) continue;
		for (const [d, p1, p2, room] of s.blocks) {
			let all = true;
			for (let p = p1; p <= p2; p++) if (!have.has(`${id}|${d}|${p}`)) all = false;
			if (all) { skipped++; continue; }
			const [status, res] = await call('POST', '/timetable', admin, {
				class_subject_id: id, weekday: d, period_from: p1, period_to: p2, room_id: roomId[(room || '').toUpperCase()] ?? null });
			if (status === 201) made++;
			else { failed++; console.log(`  ${label} ${d} ${p1}-${p2}: ${detail(res)}`); }
		}
	}
	console.log(`  ${made} blocks entered, ${skipped} already there, ${failed} failed`);
	console.log("\nDone. Teachers log in with their abbreviation in lowercase (e.g. 'opp') and the password you typed.");
}

main();
