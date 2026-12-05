// frontend/src/lib/groups.js
// Gruppen legt der Admin auf /groups an (X, Y, MED, Robotik …) – hier ist nichts mehr fest eingebaut.

// "5B", "5B · X" oder "5A + 5B · MED" – für Karten, Listen und Auswahlfelder
// class_names gibt es nur bei Fächern über mehrere Klassen
export function subjectTarget(s) {
	const classes = s.class_names?.length ? s.class_names.join(' + ') : s.class_name;
	return s.group_name ? `${classes} · ${s.group_name}` : classes;
}
