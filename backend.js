import { initializeApp } from "firebase/app";
import {
  getAuth,
  GoogleAuthProvider,
  onAuthStateChanged,
  signInWithPopup,
  signOut,
} from "firebase/auth";
import {
  getDatabase,
  ref,
  get,
  set,
  query,
  limitToLast,
  push,
  runTransaction,
} from "firebase/database";
import { firebaseConfig } from "./firebase-config.js";
const app = initializeApp(firebaseConfig),
  auth = getAuth(app),
  db = getDatabase(app);
export const observe = (cb) => onAuthStateChanged(auth, cb);
export const login = () => signInWithPopup(auth, new GoogleAuthProvider());
export const logout = () => signOut(auth);
export function bearer() {
  return auth.currentUser?.getIdToken();
}
const path = (uid, key) => ref(db, "users/" + uid + "/" + key);
const storeKey = "orion.studio.guest";
export function guest() {
  try {
    return JSON.parse(localStorage.getItem(storeKey) || "{}");
  } catch {
    return {};
  }
}
export function local(data) {
  localStorage.setItem(storeKey, JSON.stringify(data));
}
export async function load(uid) {
  const data = await Promise.all(
    ["chats", "notes", "tasks"].map((key) => get(path(uid, key))),
  );
  return {
    chats: Object.values(data[0].val() || {})
      .filter(Boolean)
      .map((s) => ({ ...s, messages: Object.values(s.messages || {}) })),
    notes: data[1].val() || "",
    tasks: Object.values(data[2].val() || {}),
  };
}
export async function save(uid, key, value, removed) {
  if (key !== "chats") return set(path(uid, key), value);
  const result = await runTransaction(
    path(uid, "chats"),
    (current) => {
      const rows = Object.values(current || {}).filter(
        (s) => s && s.id !== (removed || value.id),
      );
      return removed ? rows : [value, ...rows];
    },
    { applyLocally: false },
  );
  if (!result.committed) throw Error("Conflitto");
}
export async function forum() {
  return Object.values(
    (await get(query(ref(db, "forum/posts"), limitToLast(40)))).val() || {},
  ).reverse();
}
export function publish(content) {
  if (!auth.currentUser) throw Error();
  return push(ref(db, "forum/posts"), {
    author: auth.currentUser.displayName || "Utente Orion",
    content,
    date: new Date().toLocaleString("it-IT"),
  });
}
export async function media(action, key, value) {
  const db = await new Promise((ok, no) => {
    const r = indexedDB.open("orion-studio", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("gallery");
    r.onsuccess = () => ok(r.result);
    r.onerror = () => no(r.error);
  });
  try {
    return await new Promise((ok, no) => {
      const tx = db.transaction("gallery", "readwrite"),
        s = tx.objectStore("gallery");
      const req =
        action === "put"
          ? s.put(value, key)
          : action === "delete"
            ? s.delete(key)
            : s.getAll(IDBKeyRange.bound(key + ":", key + ":\uffff"));
      tx.oncomplete = () => ok(req.result);
      tx.onabort = () => no(tx.error);
    });
  } finally {
    db.close();
  }
}
export async function codexDraft(uid) {
  return (await get(path(uid, "codexDraft"))).val();
}
