import { initializeTestEnvironment, assertSucceeds, assertFails } from '@firebase/rules-unit-testing';
import { readFileSync } from 'node:fs';
import { doc, getDoc, collection, query, where, limit, orderBy, getDocs, setDoc, addDoc } from 'firebase/firestore';

const env = await initializeTestEnvironment({
  projectId: 'mundo-da-informatica-test',
  firestore: { rules: readFileSync(new URL('../../firestore.rules', import.meta.url), 'utf8'), host: '127.0.0.1', port: 8080 },
});
await env.withSecurityRulesDisabled(async (ctx) => {
  const db = ctx.firestore();
  await setDoc(doc(db, 'chat_rooms/todos'), { type: 'public' });
  await setDoc(doc(db, 'chat_rooms/todos/messages/m1'), { text: 'oi', createdAt: 1 });
  await setDoc(doc(db, 'chat_rooms/support_user_7'), { type: 'support', ownerSiteUserId: '7' });
  await setDoc(doc(db, 'chat_rooms/support_user_7/messages/m1'), { text: 'ajuda', createdAt: 1 });
  await setDoc(doc(db, 'chat_rooms/support_user_9'), { type: 'support', ownerSiteUserId: '9' });
  await setDoc(doc(db, 'users/u1'), { email: 'x@y' });
});

const site = (id, role = 'user') => env.authenticatedContext('site_user_' + id, { site_user_id: String(id), site_role: role }).firestore();
const googleWithClaims = env.authenticatedContext('site_user_7', { site_user_id: '7', site_role: 'admin', firebase: { sign_in_provider: 'google.com' } }).firestore();
const user7 = site(7);
const admin = site(1, 'admin');
const editor = site(2, 'editor');
const googleOnly = env.authenticatedContext('googleUid123', { firebase: { sign_in_provider: 'google.com' } }).firestore();
const forged = env.authenticatedContext('outro_uid', { site_user_id: '9', site_role: 'admin' }).firestore();
const anon = env.unauthenticatedContext().firestore();
const msgs = (db, room) => query(collection(db, `chat_rooms/${room}/messages`), orderBy('createdAt', 'desc'), limit(80));
const tickets = (db) => query(collection(db, 'chat_rooms'), where('type', '==', 'support'), limit(100));

const checks = [
  ['usuário lê sala todos', assertSucceeds(getDoc(doc(user7, 'chat_rooms/todos')))],
  ['usuário lê mensagens de todos', assertSucceeds(getDocs(msgs(user7, 'todos')))],
  ['usuário lê o próprio suporte', assertSucceeds(getDoc(doc(user7, 'chat_rooms/support_user_7')))],
  ['usuário lê mensagens do próprio suporte', assertSucceeds(getDocs(msgs(user7, 'support_user_7')))],
  ['usuário NÃO lê suporte de outro', assertFails(getDoc(doc(user7, 'chat_rooms/support_user_9')))],
  ['usuário NÃO lê mensagens de suporte de outro', assertFails(getDocs(msgs(user7, 'support_user_9')))],
  ['usuário NÃO lista chamados', assertFails(getDocs(tickets(user7)))],
  ['usuário NÃO escreve mensagem', assertFails(addDoc(collection(user7, 'chat_rooms/todos/messages'), { text: 'x' }))],
  ['admin lista chamados', assertSucceeds(getDocs(tickets(admin)))],
  ['admin lê suporte de qualquer um', assertSucceeds(getDocs(msgs(admin, 'support_user_9')))],
  ['admin NÃO escreve', assertFails(setDoc(doc(admin, 'chat_rooms/todos'), { type: 'x' }))],
  ['editor NÃO lista chamados (igual ao servidor)', assertFails(getDocs(tickets(editor)))],
  ['conta só-Google NÃO lê nada', assertFails(getDoc(doc(googleOnly, 'chat_rooms/todos')))],
  ['claims forjadas com uid errado NÃO leem', assertFails(getDoc(doc(forged, 'chat_rooms/support_user_9')))],
  ['login Google com claims copiadas NÃO lê', assertFails(getDoc(doc(googleWithClaims, 'chat_rooms/todos')))],
  ['anônimo NÃO lê', assertFails(getDoc(doc(anon, 'chat_rooms/todos')))],
  ['outras coleções fechadas', assertFails(getDoc(doc(admin, 'users/u1')))],
];
let ok = 0;
for (const [name, p] of checks) {
  try { await p; ok++; console.log('✓', name); } catch (e) { console.log('✗', name, '-', e.message.slice(0, 120)); }
}
await env.cleanup();
console.log(`${ok}/${checks.length} cenários OK`);
process.exit(ok === checks.length ? 0 : 1);
