const API = '/api';
const screen = document.getElementById('screen');
const nav = document.getElementById('bottom-nav');
const modalRoot = document.getElementById('modal-root');
let token = '';
let rememberSession = false;
let themeMediaQuery = null;
let me = null;
let activeTab = 'home';
let chatFilter = 'All';
let forumFilter = 'All';
let currentChat = null;
let currentSettings = null;
let currentPostsUser = null;
let currentPostsTitle = 'Posts';
let currentForumUser = null;
let currentForumTitle = 'Forums';
let bombModeCleanup = null;

const esc = (value='') => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const timeAgo = value => {
  const date = new Date(value); const mins = Math.max(0, Math.floor((Date.now()-date.getTime())/60000));
  if (mins < 1) return 'just now'; if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins/60); if (hours < 24) return `${hours} hr ago`;
  const days = Math.floor(hours/24); return `${days} day${days===1?'':'s'} ago`;
};
const avatar = (src, name='User', cls='avatar') => `<img class="${cls}" src="${esc(src||'/assets/avatar-placeholder.svg')}" alt="${esc(name)}" onerror="this.src='/assets/avatar-placeholder.svg'">`;
const profileButton = (id, name, image, cls='profile-trigger') => `<button type="button" class="${cls}" data-open-user="${Number(id)}" aria-label="Open ${esc(name)} profile">${avatar(image,name)}</button>`;
const logo = (cls='brand-logo') => `<img class="${cls}" src="/assets/efun-logo-white.png" alt="E FUN — Fandom Forum">`;
async function api(path, options={}) {
  const headers = {...(options.headers||{})};
  const isForm = options.body instanceof FormData;
  if (!isForm && options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(API+path, {...options, headers});
  const data = await response.json().catch(()=>({detail:'Unexpected server response'}));
  if (!response.ok) {
    if (response.status === 401 && token) { logout(false); throw new Error('Your session expired. Please sign in again.'); }
    throw new Error(data.detail || 'Request failed');
  }
  return data;
}
function setSession(data, remember=false) {
  token=data.token; me=data.user; rememberSession=remember;
  if(remember){localStorage.setItem('efun_token',token);localStorage.setItem('efun_remember_session','1');}
  else {localStorage.removeItem('efun_token');localStorage.removeItem('efun_remember_session');}
  nav.classList.remove('hidden'); screen.classList.remove('auth-active','chat-active'); applyTheme(); renderTab('home');
}
function authView(mode='welcome', error='') {
  nav.classList.add('hidden'); screen.classList.add('auth-active'); screen.classList.remove('chat-active');
  const isRegister = mode === 'register';
  const isLogin = mode === 'login';
  if (mode === 'welcome') {
    screen.innerHTML = `
      <section class="auth-screen auth-welcome">
        <div class="auth-brand-panel">${logo('auth-brand-logo')}<span>FANDOM FORUM</span></div>
        <div class="auth-welcome-copy"><h1>Enter to get closer to your fandom and explore more</h1></div>
        <div class="auth-choice-stack">
          <button class="auth-social google-auth" id="google-auth"><span class="google-g">G</span>Google</button>
          <button class="auth-social email-auth" id="email-auth"><span class="mail-icon">✉</span>Email</button>
          <button class="auth-register-link" id="register-link">Register using Email <b>Here!</b></button>
          <p class="auth-error">${esc(error)}</p>
        </div>
        <p class="auth-terms">By registering, you agree to the <b>Terms of Service</b>,<br><b>Privacy Policy</b> and <b>Cookie Policy</b>.</p>
      </section>`;
    document.getElementById('email-auth').onclick=()=>authView('login');
    document.getElementById('register-link').onclick=()=>authView('register');
    document.getElementById('google-auth').onclick=()=>showToast('Google sign-in is not connected in this course demo. Use Email instead.');
    return;
  }
  screen.innerHTML = `
    <section class="auth-screen auth-form-screen">
      <div class="auth-form-top"><button class="auth-back" id="auth-back" aria-label="Back">‹</button><div class="auth-form-title">${isRegister?'Register with Email':'Login with Email'}</div></div>
      <form class="auth-form" id="auth-form">
        ${isRegister?'<input class="auth-field" name="username" placeholder="Name" minlength="2" maxlength="32" autocomplete="name" required>':''}
        <input class="auth-field" name="email" type="email" placeholder="Email" autocomplete="email" required>
        <input class="auth-field" name="password" type="password" placeholder="Password" minlength="8" autocomplete="${isRegister?'new-password':'current-password'}" required>
        ${isRegister?'<input class="auth-field" name="confirm" type="password" placeholder="Re-enter Password" minlength="8" required><textarea class="auth-field auth-bio" name="bio" placeholder="About me (optional)" maxlength="240"></textarea><label class="auth-avatar-upload">Add profile picture (optional)<input type="file" name="avatar_file" id="register-avatar" accept="image/png,image/jpeg,image/gif,image/webp"></label>':''}
        ${isLogin?'<label class="auth-remember"><input type="checkbox" name="remember"> Remember me on this device</label><button type="button" class="auth-forgot" id="forgot-password">Forgot Password?</button>':''}
        <div class="auth-error">${esc(error)}</div>
        <button class="auth-submit" type="submit">${isRegister?'Register Now':'Login'}</button>
        <div class="auth-switch">${isRegister?'Already have an account?':'New to E FUN?'} <button type="button" id="switch-auth">${isRegister?'Login':'Register Now'}</button></div>
        <button type="button" class="auth-demo" id="demo-login">Continue as demo user</button>
      </form>
      <p class="auth-terms">By registering, you agree to the <b>Terms of Service</b>,<br><b>Privacy Policy</b> and <b>Cookie Policy</b>.</p>
    </section>`;
  document.getElementById('auth-back').onclick=()=>authView('welcome');
  document.getElementById('switch-auth').onclick=()=>authView(isRegister?'login':'register');
  document.getElementById('forgot-password')?.addEventListener('click',()=>showInfoModal('Password recovery','Email recovery is not connected to an external mail provider in this local demo. After signing in, you can change your password in Settings.'));
  document.getElementById('demo-login').onclick=async()=>{
    try { setSession(await api('/auth/login',{method:'POST',body:JSON.stringify({email:'demo@efun.app',password:'Efun2026!'})}), false); }
    catch(err){authView(mode,err.message);}
  };
  document.getElementById('auth-form').addEventListener('submit',async e=>{
    e.preventDefault(); const f=new FormData(e.currentTarget); const payload=Object.fromEntries(f.entries());
    const avatarFile=f.get('avatar_file'); const remember=!!f.get('remember');
    if(isRegister && payload.password!==payload.confirm){authView('register','The passwords do not match.');return;}
    delete payload.confirm; delete payload.avatar_file; delete payload.remember;
    try {
      const session=await api(isRegister?'/auth/register':'/auth/login',{method:'POST',body:JSON.stringify(payload)});
      token=session.token; me=session.user;
      if(isRegister && avatarFile instanceof File && avatarFile.size){const fd=new FormData();fd.append('file',avatarFile);try{me=await api('/me/avatar',{method:'POST',body:fd});}catch(uploadError){showToast(`Account created, but avatar upload failed: ${uploadError.message}`);}}
      setSession({...session,user:me}, isLogin && remember);
    } catch(err){authView(mode,err.message);}
  });
}
async function boot() {
  // By default every fresh visit starts at the welcome/login screen. Session persistence is opt-in.
  const saved=localStorage.getItem('efun_token');
  if(localStorage.getItem('efun_remember_session')==='1' && saved){
    token=saved;
    try { me=await api('/me'); nav.classList.remove('hidden'); await applyTheme(); renderTab('home'); return; }
    catch { localStorage.removeItem('efun_token'); localStorage.removeItem('efun_remember_session'); token=''; }
  } else { localStorage.removeItem('efun_token'); localStorage.removeItem('efun_remember_session'); }
  authView('welcome');
}
async function applyTheme() {
  if (!token) return;
  try {
    currentSettings = currentSettings || await api('/settings');
    const setResolvedTheme=()=>{const mode=currentSettings.theme||'dark';document.body.dataset.theme=mode==='system'?(window.matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'):mode;};
    setResolvedTheme();
    if(themeMediaQuery)themeMediaQuery.removeEventListener?.('change',themeMediaHandler);
    themeMediaQuery=window.matchMedia('(prefers-color-scheme: light)');
    themeMediaQuery.addEventListener?.('change',themeMediaHandler);
  } catch { document.body.dataset.theme='dark'; }
}
function themeMediaHandler(){if(currentSettings?.theme==='system')document.body.dataset.theme=window.matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';}
async function updateActivityBadges(){
  const badgeTargets=document.querySelectorAll('[data-notification-badge]');
  if(!badgeTargets.length)return;
  try{const data=await api('/notifications/unread-count');badgeTargets.forEach(el=>{el.hidden=!data.unread;el.setAttribute('aria-label',`${data.unread} unread notifications`);});}
  catch{badgeTargets.forEach(el=>el.hidden=true);}
}
function setActiveNav(tab) {
  activeTab=tab;
  document.querySelectorAll('.nav-item').forEach(button=>button.classList.toggle('active',button.dataset.tab===tab));
}
function header(title, action='search', back='') {
  return `<div class="view-heading">${back?`<button class="back-btn" data-back="${esc(back)}">‹</button>`:''}<h1>${title}</h1><div class="heading-actions">${action==='none'?'':`<button class="topbar-action" id="${action==='search'?'search-open':'notifications-open'}" aria-label="${action==='search'?'Search':'Notifications'}">${action==='search'?'⌕':'♧'}${action==='notifications'?'<i class="dot" data-notification-badge hidden></i>':''}</button>`}</div></div>`;
}
async function renderTab(tab) {
  currentChat=null; screen.classList.remove('auth-active','chat-active'); nav.classList.remove('hidden'); setActiveNav(tab);
  if (tab==='create') return openCreateModal();
  if (tab==='home') return renderHome();
  if (tab==='chats') return renderChats();
  if (tab==='forum') return renderForum();
  if (tab==='profile') return renderProfile();
}
function bindHeaderActions() {
  const noti=document.getElementById('notifications-open'); if(noti) noti.onclick=renderNotifications;
  const search=document.getElementById('search-open'); if(search) search.onclick=openSearch;
  updateActivityBadges();
  document.querySelectorAll('[data-back]').forEach(b=>b.onclick=()=>renderTab(b.dataset.back));
}
async function renderHome() {
  screen.innerHTML=`
    <section class="home-hero">
      <div class="topbar"><div class="home-search search-box"><span>⌕</span><input id="home-search" placeholder="Search something..."></div><button class="topbar-action" id="notifications-open" aria-label="Notifications">♧<i class="dot" data-notification-badge hidden></i></button></div>
      <div class="home-brand">${logo('home-logo')}</div>
      <div class="hero-subtitle">FANDOM FORUM</div>
    </section>
    <section class="news-section"><div class="section-heading"><h2>Latest news</h2><span class="section-note">Swipe to explore</span></div><div class="news-carousel" id="news-carousel"><div class="empty-state">Loading news...</div></div></section>
    <section class="section"><div class="section-heading"><h2>Posts</h2><button class="text-action" id="posts-more">View More</button></div><div id="home-posts"></div></section>
    <section class="section"><div class="section-heading"><h2>Forums</h2><button class="text-action" id="forums-more">View More</button></div><div id="home-forums"></div></section>
    <section class="section"><div class="section-heading"><h2>Chats</h2><button class="text-action" id="chats-more">View More</button></div><div id="home-chats"></div></section>`;
  bindHeaderActions(); updateActivityBadges();
  document.getElementById('posts-more').onclick=renderPosts;
  document.getElementById('forums-more').onclick=renderForum;
  document.getElementById('chats-more').onclick=renderChats;
  const searchInput=document.getElementById('home-search'); searchInput.addEventListener('keydown',e=>{if(e.key==='Enter')runSearch(searchInput.value)});
  const [news,posts,forums,chats]=await Promise.all([api('/news'),api('/posts?limit=3'),api('/forums'),api('/chats')]);
  document.getElementById('news-carousel').innerHTML=news.map(newsCard).join('')||'<div class="empty-state">No news yet.</div>';
  document.getElementById('home-posts').innerHTML=posts.map(postCard).join('')||'<div class="empty-state">No posts yet. Create the first one!</div>';
  document.getElementById('home-forums').innerHTML=forums.slice(0,3).map(forumCard).join('')||'<div class="empty-state">No discussions yet.</div>';
  document.getElementById('home-chats').innerHTML=chats.slice(0,3).map(chatMini).join('')||'<div class="empty-state">No chats yet.</div>';
  bindPostActions(); bindForumActions(); bindChatActions();
}
function newsCard(n) {
  return `<article class="news-card" style="background-image:linear-gradient(180deg,#0b142100 20%,#080d19e8 100%),url('${esc(n.image||'/assets/community-cover.jpg')}')"><span class="news-category">${esc(n.category)}</span><div><h3>${esc(n.title)}</h3><p>${esc(n.excerpt)}</p><small>${timeAgo(n.created_at)}</small></div></article>`;
}
function postCard(p) {
  return `<article class="post-card" data-post="${p.id}">
    <button type="button" class="post-image-button" data-view-image="${esc(p.image||'/assets/community-cover.jpg')}" aria-label="View image full size"><img class="post-thumb" src="${esc(p.image||'/assets/community-cover.jpg')}" alt="" onerror="this.src='/assets/community-cover.jpg'"></button>
    <div class="post-content"><div class="post-meta"><span>${timeAgo(p.created_at)}</span><div class="card-owner-actions"><button class="card-dots" data-post-details="${p.id}" aria-label="Details">•••</button>${p.user_id===me.id?`<button class="card-delete" data-delete-post-card="${p.id}" aria-label="Delete your post">Delete</button>`:''}</div></div>
      <div class="post-author">${profileButton(p.user_id,p.username,p.avatar,'inline-profile-trigger')} <button class="author-name" data-open-user="${p.user_id}">${esc(p.username)}</button> <span>| ${esc(p.category)}</span></div><button class="post-title post-title-button" data-post-details="${p.id}">${esc(p.title)}</button><p class="post-excerpt">${esc(p.body)}</p>
      <div class="post-actions"><button class="action-btn ${p.liked?'liked':''}" data-like-post="${p.id}">♡ <span>${p.likes}</span></button><button class="action-btn" data-comment="${p.id}">☏ <span>${p.comments}</span></button><button class="action-btn" data-share-post="${p.id}">↗ <span>Share</span></button></div>
    </div></article>`;
}
function forumCard(f) {
  return `<article class="discussion-card compact-card"><div class="compact-top"><span>${timeAgo(f.created_at)}</span><div class="card-owner-actions"><span class="category-pill">f/${esc(f.category)}</span>${f.user_id===me.id?`<button class="card-delete" data-delete-forum-card="${f.id}" aria-label="Delete your discussion">Delete</button>`:''}</div></div>
    <div class="compact-body"><div class="compact-user">${profileButton(f.user_id,f.username,f.avatar,'inline-profile-trigger')}<div><button class="author-name" data-open-user="${f.user_id}">${esc(f.username)}</button><div class="compact-sub">Member Discussion</div></div></div><button class="forum-open-area" data-open-forum="${f.id}"><p>${esc(f.body)}</p></button></div>
    <div class="card-stats"><button class="action-btn ${f.liked?'liked':''}" data-like-forum="${f.id}">♡ ${f.likes}</button><button class="action-btn" data-open-forum="${f.id}">☏ ${f.comments||0} replies</button><button class="action-btn" data-share-forum="${f.id}">↗ Share</button></div></article>`;
}
function chatMini(c) {
  const direct = c.chat_type === 'direct';
  const last = c.last_message?.body ? esc(c.last_message.body) : (direct ? 'Private conversation' : `${c.participants} members · ${c.online_count} online`);
  const ownerActions = !direct && c.is_owner ? `<button class="card-delete" data-delete-group-chat="${c.id}" aria-label="Delete your group chat">Delete</button>` : '';
  return `<article class="chat-mini ${direct?'direct-chat-mini':'group-chat-mini'}" data-chat-card="${c.id}">${avatar(c.cover,c.title,'chat-mini-cover')}<div class="chat-mini-content">${direct?'<span class="direct-chat-label">PRIVATE MESSAGE · 1 TO 1</span>':`<div class="chat-admin">${esc(c.category||'Community')} · ${esc(c.invite_policy||'creator')} invites</div>`}<button class="chat-title-button" data-chat-info="${c.id}">${esc(c.title)}</button><div class="chat-online">${last}</div><div class="chat-mini-actions">${c.joined?`<button class="small-primary" data-open-chat="${c.id}">Open ${direct?'Conversation':'Chat'}</button>`:`<button class="small-outline" data-chat-info="${c.id}">View & Join</button>`}${ownerActions}</div></div></article>`;
}

function bindPostActions() {
  document.querySelectorAll('[data-like-post]').forEach(b=>b.onclick=async()=>{if(b.dataset.busy==='1')return;b.dataset.busy='1';try{const result=await api(`/posts/${b.dataset.likePost}/like`,{method:'POST'});b.classList.toggle('liked',result.liked);const count=b.querySelector('span')||b;b.innerHTML=`${result.liked?'♥':'♡'} <span>${result.likes}</span>`;document.querySelectorAll(`[data-post="${b.dataset.likePost}"] [data-like-post]`).forEach(other=>{other.classList.toggle('liked',result.liked);other.innerHTML=`${result.liked?'♥':'♡'} <span>${result.likes}</span>`;});}catch(e){showToast(e.message);}finally{b.dataset.busy='0';}});
  document.querySelectorAll('[data-comment]').forEach(b=>b.onclick=()=>openComments(Number(b.dataset.comment)));
  document.querySelectorAll('[data-post-details]').forEach(b=>b.onclick=()=>openPostDetail(Number(b.dataset.postDetails)));
  document.querySelectorAll('[data-share-post]').forEach(b=>b.onclick=()=>shareLink(`/post/${b.dataset.sharePost}`));
  document.querySelectorAll('[data-delete-post-card]').forEach(b=>b.onclick=()=>deleteOwnPost(Number(b.dataset.deletePostCard),false));
  bindUserActions(); bindImageViewers();
}
function bindForumActions() {
  document.querySelectorAll('[data-like-forum]').forEach(b=>b.onclick=async()=>{if(b.dataset.busy==='1')return;b.dataset.busy='1';try{const result=await api(`/forums/${b.dataset.likeForum}/like`,{method:'POST'});b.classList.toggle('liked',result.liked);b.textContent=`${result.liked?'♥':'♡'} ${result.likes}`;}catch(e){showToast(e.message);}finally{b.dataset.busy='0';}});
  document.querySelectorAll('[data-open-forum]').forEach(b=>b.onclick=()=>openForumDetail(Number(b.dataset.openForum)));
  document.querySelectorAll('[data-share-forum]').forEach(b=>b.onclick=()=>shareLink(`/forum/${b.dataset.shareForum}`));
  document.querySelectorAll('[data-delete-forum-card]').forEach(b=>b.onclick=()=>deleteOwnForum(Number(b.dataset.deleteForumCard),false));
  bindUserActions();
}
function bindChatActions() {
  document.querySelectorAll('[data-open-chat]').forEach(b=>b.onclick=()=>openChat(Number(b.dataset.openChat)));
  document.querySelectorAll('[data-chat-info]').forEach(b=>b.onclick=()=>openChatDetails(Number(b.dataset.chatInfo)));
  document.querySelectorAll('[data-delete-group-chat]').forEach(b=>b.onclick=()=>deleteGroupChat(Number(b.dataset.deleteGroupChat)));
}
async function refreshCurrentFeed() {
  if(activeTab==='home') return renderHome();
  if(activeTab==='forum') return renderForum();
  if(activeTab==='chats') return renderChats();
  if(activeTab==='profile') return renderProfile();
}
async function renderPosts(userId=null, title='Posts') {
  currentPostsUser=userId; currentPostsTitle=title;
  setActiveNav('home');
  const posts=await api(userId?`/posts?limit=100&user_id=${userId}`:'/posts?limit=100');
  screen.innerHTML=`${header(title,'search')}<div class="filters"><button class="filter-chip active">All posts</button><span class="filter-spacer"></span><button class="outline-btn" id="new-post">＋ Create post</button></div><div class="feed-list">${posts.map(postCard).join('')||'<div class="empty-state"><strong>No posts yet</strong>Share the first post with the community.</div>'}</div>`;
  bindHeaderActions(); document.getElementById('new-post').onclick=()=>openCreateModal('post'); bindPostActions();
}
async function renderForum(userId=null, title='Forums') {
  currentForumUser=userId; currentForumTitle=title;
  setActiveNav('forum');
  const forums=await api(userId?`/forums?user_id=${userId}`:'/forums');
  const categories=['All',...new Set(forums.map(f=>f.category))];
  screen.innerHTML=`${header(title,'search')}<div class="filters">${categories.map(c=>`<button class="filter-chip ${forumFilter===c?'active':''}" data-forum-filter="${esc(c)}">${esc(c)}</button>`).join('')}</div><div class="toolbar"><button class="outline-btn" id="new-forum">＋ Start a discussion</button></div><div class="feed-list" id="forum-list"></div>`;
  bindHeaderActions(); document.getElementById('new-forum').onclick=()=>openCreateModal('forum');
  document.querySelectorAll('[data-forum-filter]').forEach(b=>b.onclick=()=>{forumFilter=b.dataset.forumFilter;renderForum(userId,title);});
  const selected=forumFilter==='All'?forums:forums.filter(f=>f.category===forumFilter);
  document.getElementById('forum-list').innerHTML=selected.map(forumCard).join('')||'<div class="empty-state"><strong>No discussions in this category</strong>Start a new topic to get the conversation going.</div>';
  bindForumActions();
}
async function renderChats(userId=null,title='Chats') {
  setActiveNav('chats');
  const chats=await api('/chats');
  const visible=userId?chats.filter(c=>c.chat_type!=='direct' && c.created_by===userId):chats;
  const directChats=userId?[]:visible.filter(c=>c.chat_type==='direct');
  const groups=visible.filter(c=>c.chat_type!=='direct');
  const shown=chatFilter==='Joined'?groups.filter(c=>c.joined):chatFilter==='New'?groups.filter(c=>!c.joined):groups;
  screen.innerHTML=`${header(title,'search')}
    ${!userId?`<section class="private-messages-section"><div class="section-heading"><h2>Private messages</h2><span class="section-note">One-to-one</span></div><div class="feed-list">${directChats.map(chatMini).join('')||'<div class="empty-state">No private conversations yet. Open a member profile and choose Message.</div>'}</div></section>`:''}
    <section class="group-chats-section"><div class="section-heading"><h2>${userId?'Created group chats':'Group chats'}</h2></div><div class="filters">${['All','Joined','New'].map(c=>`<button class="filter-chip ${chatFilter===c?'active':''}" data-chat-filter="${c}">${c}</button>`).join('')}</div><div class="toolbar"><button class="outline-btn" id="new-chat">＋ Create a chat</button></div><div class="feed-list" id="chat-list">${shown.map(chatMini).join('')||'<div class="empty-state"><strong>No group chats here</strong>Create a new room or join an existing community.</div>'}</div></section>`;
  bindHeaderActions(); document.getElementById('new-chat').onclick=()=>openCreateModal('chat');
  document.querySelectorAll('[data-chat-filter]').forEach(b=>b.onclick=()=>{chatFilter=b.dataset.chatFilter;renderChats(userId,title);}); bindChatActions();
}
async function openChatDetails(id) {
  try {
    const chat=await api(`/chats/${id}`);
    const members=chat.members||[];
    const isDirect=chat.chat_type==='direct';
    const isOwner=!!chat.is_owner;
    const invitePolicyLabel={creator:'Only the creator',admins:'Admins and creator',members:'Any group member'}[chat.invite_policy]||'Only the creator';
    const actions=isDirect
      ? '<button class="primary-btn" id="detail-open-chat">Open Conversation</button>'
      : `${chat.joined?'<button class="primary-btn" id="detail-open-chat">Open Chat</button>':'<button class="primary-btn" id="detail-join-chat">Join Chat</button>'}${chat.joined?'<button class="outline-btn" id="detail-leave-chat">Leave Chat</button>':''}${isOwner?'<button class="danger-btn" id="detail-delete-chat">Delete Chat</button>':''}`;
    const memberRows=members.map(m=>`<div class="member-row">${profileButton(m.id,m.username,m.avatar,'inline-profile-trigger')}<div><button class="author-name" data-open-user="${m.id}">${esc(m.username)}</button><small>${m.role==='creator'?'Creator':m.role==='admin'?'Administrator':'Member'}</small></div><span class="presence ${m.is_online?'online':''}">${m.is_online?'Online':'Offline'}</span>${isOwner&&m.id!==me.id?`<button class="small-outline" data-chat-role-user="${m.id}" data-chat-role="${m.role==='admin'?'member':'admin'}">${m.role==='admin'?'Remove admin':'Make admin'}</button>`:''}</div>`).join('');
    let candidateOptions='';
    if(chat.can_invite){
      const candidates=await api(`/chats/${id}/inviteable-users`);
      candidateOptions=candidates.map(u=>`<option value="${u.id}">${esc(u.username)}</option>`).join('');
    }
    const invitePanel=!isDirect&&chat.joined&&chat.can_invite?`<div class="chat-invite-panel"><div class="modal-section-title">Invite participant</div><form id="chat-invite-form" class="inline-invite-form"><select class="field" name="user_id" required>${candidateOptions||'<option value="">No users available</option>'}</select><button class="small-primary" ${candidateOptions?'':'disabled'}>Invite</button></form></div>`:'';
    const policyPanel=!isDirect&&isOwner?`<div class="chat-policy-panel"><div class="modal-section-title">Who can invite?</div><form id="chat-policy-form" class="inline-invite-form"><select class="field" name="invite_policy"><option value="creator" ${chat.invite_policy==='creator'?'selected':''}>Only creator</option><option value="admins" ${chat.invite_policy==='admins'?'selected':''}>Admins and creator</option><option value="members" ${chat.invite_policy==='members'?'selected':''}>Any group member</option></select><button class="small-primary">Save</button></form><small>Only the creator can change this rule and appoint administrators.</small></div>`:'';
    showModal(isDirect?'Private conversation':'Chat information',`${!isDirect?`<div class="chat-detail-cover" style="background-image:url('${esc(chat.cover)}')"></div>`:''}<div class="chat-detail-heading"><h3>${esc(chat.title)}</h3><span class="category-pill">${isDirect?'Private message':esc(chat.category)}</span></div><p class="chat-detail-description">${esc(chat.description||'No description added yet.')}</p><div class="chat-stat-grid"><div><b>${chat.participants}</b><span>${isDirect?'Participants':'Members'}</span></div><div><b>${chat.online_count}</b><span>Online</span></div><div><b>${esc(chat.admin)}</b><span>${isDirect?'Started by':'Creator'}</span></div></div>${!isDirect?`<div class="invite-policy-note">Invitation rule: ${invitePolicyLabel}</div>`:''}<div class="modal-section-title">Members (${members.length})</div><div class="member-list">${memberRows||'<div class="empty-state">No visible members yet.</div>'}</div>${policyPanel}${invitePanel}<div class="modal-actions chat-detail-actions">${actions}</div>`);
    bindUserActions();
    document.getElementById('detail-open-chat')?.addEventListener('click',()=>{closeModal();openChat(id);});
    document.getElementById('detail-join-chat')?.addEventListener('click',async()=>{try{await api(`/chats/${id}/join`,{method:'POST'});closeModal();showToast('You joined the chat');await renderChats();await openChat(id);}catch(e){showToast(e.message);}});
    document.getElementById('detail-leave-chat')?.addEventListener('click',()=>leaveGroupChat(id));
    document.getElementById('detail-delete-chat')?.addEventListener('click',()=>deleteGroupChat(id));
    document.getElementById('chat-policy-form')?.addEventListener('submit',async e=>{e.preventDefault();try{const invite_policy=new FormData(e.currentTarget).get('invite_policy');await api(`/chats/${id}/invite-policy`,{method:'PATCH',body:JSON.stringify({invite_policy})});showToast('Invitation permissions updated');await openChatDetails(id);}catch(err){showToast(err.message);}});
    document.getElementById('chat-invite-form')?.addEventListener('submit',async e=>{e.preventDefault();try{const user_id=Number(new FormData(e.currentTarget).get('user_id'));await api(`/chats/${id}/invites`,{method:'POST',body:JSON.stringify({user_id})});showToast('Participant invited');await openChatDetails(id);}catch(err){showToast(err.message);}});
    document.querySelectorAll('[data-chat-role-user]').forEach(b=>b.addEventListener('click',async()=>{try{await api(`/chats/${id}/members/${b.dataset.chatRoleUser}/role`,{method:'PATCH',body:JSON.stringify({role:b.dataset.chatRole})});showToast('Member role updated');await openChatDetails(id);}catch(err){showToast(err.message);}}));
  } catch(err) { showToast(err.message); }
}

async function openChat(id) {
  const chat=await api(`/chats/${id}`);
  if(!chat.joined){return openChatDetails(id);}
  currentChat=chat; screen.classList.add('chat-active'); nav.classList.add('hidden');
  const messages=await api(`/chats/${id}/messages`);
  screen.innerHTML=`<section class="chat-room"><header class="room-header"><button class="back-btn" id="room-back">‹</button>${avatar(chat.cover,chat.title,'room-avatar')}<button class="room-head-info" id="room-info"><strong>${esc(chat.title)}</strong><small>${chat.online_count} online · ${chat.participants} members</small></button><button class="room-more" id="room-more">•••</button></header><div class="message-list" id="message-list">${messages.map(messageBubble).join('')||'<div class="empty-state"><strong>Welcome to the chat</strong>Say hello and start the conversation.</div>'}</div><form class="message-form" id="message-form"><label class="attach-button" title="Attach a file">＋<input type="file" id="chat-file" hidden accept="image/*,.pdf,.txt,.zip,.mp3,.ogg,.wav,.mp4,.webm"></label><input name="body" placeholder="Message..." maxlength="2000" autocomplete="off"><button class="send-btn" type="submit">➤</button></form></section>`;
  document.getElementById('room-back').onclick=()=>{nav.classList.remove('hidden');renderChats();};
  document.getElementById('room-info').onclick=()=>openChatDetails(id);
  document.getElementById('room-more').onclick=()=>openChatDetails(id);
  const list=document.getElementById('message-list'); list.scrollTop=list.scrollHeight;
  document.getElementById('chat-file').onchange=async e=>{
    const file=e.target.files[0]; if(!file)return;
    const fd=new FormData(); fd.append('file',file);
    try {await api(`/chats/${id}/attachments`,{method:'POST',body:fd}); await refreshChatMessages(id);}
    catch(err){showToast(err.message);} finally {e.target.value='';}
  };
  document.getElementById('message-form').onsubmit=async e=>{
    e.preventDefault(); const input=e.currentTarget.elements.body; const body=input.value.trim(); if(!body)return;
    input.value='';
    try {await api(`/chats/${id}/messages`,{method:'POST',body:JSON.stringify({body})});await refreshChatMessages(id);}
    catch(err){showToast(err.message);input.value=body;}
  };
}
async function refreshChatMessages(id) {
  const messages=await api(`/chats/${id}/messages`); const list=document.getElementById('message-list'); if(!list)return;
  list.innerHTML=messages.map(messageBubble).join(''); list.scrollTop=list.scrollHeight;
}
function messageBubble(m) {
  if(m.is_system) return `<div class="system-message"><span>${esc(m.body)}</span></div>`;
  let attachment='';
  if(m.attachment_url){
    const image=(m.attachment_type||'').startsWith('image/');
    attachment=image?`<a href="${esc(m.attachment_url)}" target="_blank"><img class="message-image" src="${esc(m.attachment_url)}" alt="${esc(m.attachment_name)}"></a>`:`<a class="message-file" href="${esc(m.attachment_url)}" target="_blank" download><span>▤</span><span><b>${esc(m.attachment_name)}</b><small>Open attachment</small></span></a>`;
  }
  return `<div class="message ${m.user_id===me.id?'mine':''}">${m.user_id===me.id?'':`<div class="message-author">${esc(m.username)}</div>`}${m.body?`<div>${esc(m.body)}</div>`:''}${attachment}<div class="message-time">${new Date(m.created_at).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</div></div>`;
}
async function openComments(postId) {
  const [comments,posts]=await Promise.all([api(`/posts/${postId}/comments`),api('/posts')]); const post=posts.find(p=>p.id===postId);
  showModal('Comments',`${post?`<div class="comment-context"><b>${esc(post.title)}</b><p>${esc(post.body)}</p></div>`:''}<div id="comment-list">${comments.map(commentBubble).join('')||'<div class="empty-state">No comments yet. Start the conversation.</div>'}</div><form class="modal-form" id="comment-form"><textarea class="textarea" name="body" placeholder="Add a comment..." required maxlength="1000"></textarea><button class="primary-btn">Send comment</button></form>`);
  bindUserActions();
  document.querySelectorAll('[data-delete-post-comment]').forEach(b=>b.onclick=async()=>{
    if(!confirm('Delete your comment?'))return;
    try{await api(`/posts/${postId}/comments/${b.dataset.deletePostComment}`,{method:'DELETE'});await openComments(postId);if(screen.querySelector('#home-posts'))await renderHome();else if(activeTab==='home')await renderPosts(currentPostsUser,currentPostsTitle);}catch(err){showToast(err.message);}
  });
  document.getElementById('comment-form').onsubmit=async e=>{e.preventDefault();const body=new FormData(e.currentTarget).get('body');try{await api(`/posts/${postId}/comments`,{method:'POST',body:JSON.stringify({body})});await openComments(postId);if(screen.querySelector('#home-posts'))await renderHome();else if(activeTab==='home')await renderPosts(currentPostsUser,currentPostsTitle);}catch(err){showToast(err.message);}};
}
function commentBubble(c) { return `<div class="comment-bubble">${profileButton(c.user_id,c.username,c.avatar,'inline-profile-trigger')}<div class="comment-bubble-content"><button class="author-name" data-open-user="${c.user_id}">${esc(c.username)}</button><p>${esc(c.body)}</p><small>${timeAgo(c.created_at)}</small></div>${c.user_id===me.id?`<button class="text-action comment-delete" data-delete-post-comment="${c.id}">Delete</button>`:''}</div>`; }
async function openPostDetail(id) {
  const posts=await api('/posts?limit=100'); const p=posts.find(x=>x.id===id); if(!p)return;
  const ownerActions=p.user_id===me.id?'<button class="danger-btn" id="post-delete-own">Delete post</button>':'';
  showModal('Post',`<div class="post-detail"><div class="compact-user">${profileButton(p.user_id,p.username,p.avatar,'inline-profile-trigger')}<div><button class="author-name" data-open-user="${p.user_id}">${esc(p.username)}</button><div class="compact-sub">${esc(p.category)} · ${timeAgo(p.created_at)}</div></div></div>${p.image?`<button class="image-viewer-trigger post-detail-image-trigger" data-view-image="${esc(p.image)}" aria-label="View image full size"><img class="post-detail-image" src="${esc(p.image)}" alt="Post image"></button>`:''}<h3>${esc(p.title)}</h3><p>${esc(p.body)}</p><div class="card-stats"><button class="action-btn ${p.liked?'liked':''}" data-like-post="${p.id}">${p.liked?'♥':'♡'} <span>${p.likes}</span></button><button class="action-btn" data-comment="${p.id}">☏ <span>${p.comments}</span> comments</button></div><button class="primary-btn" id="post-open-comments">View comments</button>${ownerActions}</div>`);
  document.getElementById('post-open-comments').onclick=()=>openComments(id); bindPostActions(); bindImageViewers(); bindUserActions();
  document.getElementById('post-delete-own')?.addEventListener('click',()=>deleteOwnPost(id,true));
}
async function openForumDetail(forumId) {
  const [forum,comments]=await Promise.all([api(`/forums/${forumId}`),api(`/forums/${forumId}/comments`)]);
  const ownerActions=forum.user_id===me.id?'<button class="danger-btn" id="forum-delete-own">Delete discussion</button>':'';
  showModal('Discussion',`<article class="forum-detail-root"><div class="compact-user">${profileButton(forum.user_id,forum.username,forum.avatar,'inline-profile-trigger')}<div><button class="author-name" data-open-user="${forum.user_id}">${esc(forum.username)}</button><div class="compact-sub">f/${esc(forum.category)} · ${timeAgo(forum.created_at)}</div></div></div><p>${esc(forum.body)}</p><div class="card-stats"><button class="action-btn ${forum.liked?'liked':''}" id="forum-detail-like">♡ ${forum.likes}</button><span>☏ ${forum.comments} replies</span></div>${ownerActions}</article><div class="thread-heading">Comments and replies</div><div id="forum-thread">${renderCommentTree(comments,null)}</div><form class="modal-form" id="forum-reply-form"><textarea class="textarea" name="body" placeholder="Write a comment..." maxlength="1000" required></textarea><button class="primary-btn">Reply</button></form>`);
  bindUserActions();
  document.getElementById('forum-detail-like').onclick=async()=>{const result=await api(`/forums/${forumId}/like`,{method:'POST'});document.getElementById('forum-detail-like').textContent=`${result.liked?'♥':'♡'} ${result.likes}`;document.getElementById('forum-detail-like').classList.toggle('liked',result.liked);if(activeTab==='forum')renderForum();};
  document.getElementById('forum-delete-own')?.addEventListener('click',()=>deleteOwnForum(forumId,true));
  document.querySelectorAll('[data-reply-to]').forEach(b=>b.onclick=()=>{
    const parent=Number(b.dataset.replyTo); const form=document.getElementById('forum-reply-form'); form.elements.body.value=`@${b.dataset.replyName} `; form.dataset.parentId=String(parent); form.querySelector('button').textContent='Send reply'; form.elements.body.focus();
  });
  document.querySelectorAll('[data-delete-forum-comment]').forEach(b=>b.onclick=async()=>{if(!confirm('Delete your comment and its nested replies?'))return;try{await api(`/forums/${forumId}/comments/${b.dataset.deleteForumComment}`,{method:'DELETE'});if(screen.querySelector('#home-forums'))await renderHome();else await renderForum(currentForumUser,currentForumTitle);await openForumDetail(forumId);}catch(e){showToast(e.message);}});
  document.getElementById('forum-reply-form').onsubmit=async e=>{e.preventDefault();const form=e.currentTarget;const body=form.elements.body.value;const parent_id=form.dataset.parentId?Number(form.dataset.parentId):null;try{await api(`/forums/${forumId}/comments`,{method:'POST',body:JSON.stringify({body,parent_id})});if(screen.querySelector('#home-forums'))await renderHome();else await renderForum(currentForumUser,currentForumTitle);await openForumDetail(forumId);}catch(err){showToast(err.message);}};
}
function renderCommentTree(comments,parentId,depth=0) {
  const children=comments.filter(c=>(c.parent_id??null)===(parentId??null));
  return children.map(c=>`<div class="thread-comment" style="--depth:${Math.min(depth,3)}"><div class="thread-comment-main">${avatar(c.avatar,c.username)}<div class="thread-comment-body"><b>${esc(c.username)}</b><p>${esc(c.body)}</p><small>${timeAgo(c.created_at)}</small><button class="text-action reply-action" data-reply-to="${c.id}" data-reply-name="${esc(c.username)}">Reply</button>${c.user_id===me.id?`<button class="text-action comment-delete" data-delete-forum-comment="${c.id}">Delete</button>`:''}</div></div>${renderCommentTree(comments,c.id,depth+1)}</div>`).join('');
}
function openCreateModal(type='chooser') {
  if(type==='chooser'){
    showModal('Create',`<div class="create-choice-grid"><button class="create-choice" data-create-type="post"><span>▧</span><b>Post</b><small>Share an image, thought or update</small></button><button class="create-choice" data-create-type="forum"><span>☷</span><b>Forum</b><small>Start a threaded discussion</small></button><button class="create-choice" data-create-type="chat"><span>▣</span><b>Chat</b><small>Create a community room</small></button></div>`);
    document.querySelectorAll('[data-create-type]').forEach(b=>b.onclick=()=>openCreateModal(b.dataset.createType)); return;
  }
  const title=type==='forum'?'Start a discussion':type==='chat'?'Create a chat':'Create a post';
  const form=type==='chat'?`<label>Chat name<input class="field" name="title" placeholder="Name your chat" maxlength="80" required></label><label>Category<input class="field" name="category" list="category-options" value="Community" maxlength="32" required></label><label>Description<textarea class="textarea" name="description" placeholder="What is this chat about?" maxlength="400"></textarea></label><label>Who can invite participants?<select class="field" name="invite_policy"><option value="creator" selected>Only me (creator)</option><option value="admins">Admins and creator</option><option value="members">Any group member</option></select></label><label>Chat cover image (optional)<input class="field" type="file" id="create-image" name="image_file" accept="image/png,image/jpeg,image/gif,image/webp"></label><div class="upload-preview" id="upload-preview"></div>`:type==='forum'?`<label>Category<input class="field" name="category" list="category-options" placeholder="e.g. Vocaloid, Anime, Art" maxlength="32" required></label><label>Your discussion<textarea class="textarea" name="body" placeholder="What would you like to discuss?" maxlength="2000" required></textarea></label>`:`<label>Title<input class="field" name="title" placeholder="Give your post a title" maxlength="100" required></label><label>Category<input class="field" name="category" list="category-options" placeholder="e.g. Art, Anime, Vocaloid" value="Art" maxlength="32" required></label><label>Description<textarea class="textarea" name="body" placeholder="Share something with the community..." maxlength="2000" required></textarea></label><label>Add image (optional)<input class="field" type="file" id="create-image" name="image_file" accept="image/png,image/jpeg,image/gif,image/webp"></label><div class="upload-preview" id="upload-preview"></div>`;
  showModal(title,`<form class="modal-form" id="create-form">${form}<datalist id="category-options"><option value="Art"></option><option value="Information"></option><option value="Survey"></option><option value="Furry"></option><option value="DnD"></option><option value="Minecraft"></option><option value="Project Sekai"></option><option value="Vocaloid"></option><option value="Anime"></option><option value="Music"></option><option value="Role-play"></option></datalist><div class="modal-error" id="create-error"></div><button class="primary-btn">${type==='forum'?'Publish Discussion':type==='chat'?'Create Chat':'Publish Post'}</button></form>`);
  const createImage=document.getElementById('create-image');
  createImage?.addEventListener('change',()=>{const preview=document.getElementById('upload-preview');const file=createImage.files?.[0];if(!preview)return;preview.innerHTML='';if(file){if(!file.type.startsWith('image/')){showToast('Please choose an image file');createImage.value='';return;}const img=document.createElement('img');img.src=URL.createObjectURL(file);img.onload=()=>URL.revokeObjectURL(img.src);img.alt='Selected image preview';preview.appendChild(img);}});
  document.getElementById('create-form').onsubmit=async e=>{
    e.preventDefault(); const form=e.currentTarget; const submit=form.querySelector('button[type="submit"],button:not([type])'); const errorBox=document.getElementById('create-error');
    if(submit){submit.disabled=true;submit.textContent='Uploading…';}
    const formData=new FormData(form);const payload=Object.fromEntries(formData.entries());const imageFile=formData.get('image_file');delete payload.image_file;
    try {
      if(imageFile instanceof File && imageFile.size){const uploadData=new FormData();uploadData.append('file',imageFile);const upload=await api('/media/upload',{method:'POST',body:uploadData});if(type==='chat')payload.cover=upload.url;else payload.image=upload.url;}
      const endpoint=type==='forum'?'/forums':type==='chat'?'/chats':'/posts';
      const created=await api(endpoint,{method:'POST',body:JSON.stringify(payload)});
      closeModal(); showToast(type==='forum'?'Discussion published':type==='chat'?'Chat created':'Post published');
      if(type==='forum'){forumFilter='All';await renderForum();}
      if(type==='post'){await renderHome();}
      if(type==='chat'){await renderChats();await openChatDetails(created.id);}
    } catch(err){const box=document.getElementById('create-error');if(box)box.textContent=err.message;else showToast(`Created item could not be displayed: ${err.message}`);}
    finally{const button=document.querySelector('#create-form button.primary-btn');if(button){button.disabled=false;button.textContent=type==='forum'?'Publish Discussion':type==='chat'?'Create Chat':'Publish Post';}}
  };
}
async function renderProfile() {
  setActiveNav('profile');
  const [posts,forums,chats]=await Promise.all([api(`/posts?user_id=${me.id}&limit=100`),api(`/forums?user_id=${me.id}`),api('/chats')]);
  const myChats=chats.filter(c=>c.chat_type!=='direct' && c.created_by===me.id);
  screen.innerHTML=`${header('Profile','notifications')}<section class="profile-head">${avatar(me.avatar,me.username,'profile-avatar')}<div class="profile-info"><div class="profile-name">${esc(me.username)}</div><div class="profile-email">${esc(me.email)}</div><p>${esc(me.bio||'Add a short bio about yourself.')}</p></div></section><div class="profile-stats"><button data-profile-action="posts"><b>${posts.length}</b><span>My Posts</span></button><button data-profile-action="forums"><b>${forums.length}</b><span>My Forums</span></button><button data-profile-action="chats"><b>${myChats.length}</b><span>My Chats</span></button></div><div class="profile-menu"><button class="profile-row" data-profile-action="edit">Edit Profile <span>›</span></button><button class="profile-row" data-profile-action="friends">Friends & Requests <span>›</span></button><button class="profile-row" data-profile-action="blocks">Blocked accounts <span>›</span></button><button class="profile-row" data-profile-action="settings">Settings & Privacy <span>›</span></button><button class="profile-row" data-profile-action="contact">Contact Us <span>›</span></button><button class="profile-row bomb-profile-action" data-profile-action="bomb">💣 Chaos mode <span>Try it</span></button><button class="profile-row danger" data-profile-action="logout">Logout <span></span></button><div class="profile-version">E FUN · App Version 2.3</div></div>`;
  bindHeaderActions(); document.querySelectorAll('[data-profile-action]').forEach(b=>b.onclick=()=>profileAction(b.dataset.profileAction));
}
async function profileAction(action) {
  if(action==='edit')return openEditProfile(); if(action==='logout')return logout();
  if(action==='posts')return renderPosts(me.id,'My Posts');
  if(action==='forums'){forumFilter='All';return renderForum(me.id,'My Forums');}
  if(action==='chats'){chatFilter='All';return renderMyChats();}
  if(action==='friends')return openFriendsModal(); if(action==='blocks')return openBlockList();
  if(action==='contact')return showInfoModal('Contact Us','For this course prototype, contact support at hello@efun.app.');
  if(action==='bomb')return activateBombMode();
  if(action==='settings')return openSettings();
}
async function renderMyChats() {
  setActiveNav('profile'); const chats=await api('/chats'); const mine=chats.filter(c=>c.chat_type!=='direct' && c.created_by===me.id);
  screen.innerHTML=`${header('My Chats','none','profile')}<div class="feed-list">${mine.map(chatMini).join('')||'<div class="empty-state"><strong>You have not created any chats yet</strong>Create a chat to bring your community together.</div>'}</div>`; bindHeaderActions();bindChatActions();
}
function openEditProfile() {
  showModal('Edit Profile',`<form class="modal-form" id="edit-form"><div class="edit-avatar-row">${avatar(me.avatar,me.username,'edit-avatar')}<label class="upload-avatar-label">Change avatar<input type="file" id="avatar-file" accept="image/png,image/jpeg,image/gif,image/webp" hidden></label></div><label>Username<input class="field" name="username" value="${esc(me.username)}" minlength="2" maxlength="32" required></label><label>Email<input class="field" type="email" name="email" value="${esc(me.email)}" required></label><label>About me<textarea class="textarea" name="bio" maxlength="240">${esc(me.bio||'')}</textarea></label><div class="modal-error" id="edit-error"></div><button class="primary-btn">Save changes</button></form>`);
  document.getElementById('avatar-file').onchange=async e=>{const file=e.target.files[0];if(!file)return;const fd=new FormData();fd.append('file',file);try{me=await api('/me/avatar',{method:'POST',body:fd});openEditProfile();showToast('Avatar updated');}catch(err){document.getElementById('edit-error').textContent=err.message;}};
  document.getElementById('edit-form').onsubmit=async e=>{e.preventDefault();const payload=Object.fromEntries(new FormData(e.currentTarget).entries());try{me=await api('/me',{method:'PATCH',body:JSON.stringify(payload)});closeModal();renderProfile();showToast('Profile saved');}catch(err){document.getElementById('edit-error').textContent=err.message;}};
}
async function openSettings() {
  currentSettings=await api('/settings');
  showModal('Settings & Privacy',`<form class="modal-form settings-form" id="settings-form"><label>App theme<select class="field" name="theme"><option value="dark" ${currentSettings.theme==='dark'?'selected':''}>Dark</option><option value="light" ${currentSettings.theme==='light'?'selected':''}>Light</option><option value="system" ${currentSettings.theme==='system'?'selected':''}>System default</option></select></label><label class="setting-switch"><span><b>Notifications</b><small>Receive activity notifications</small></span><input type="checkbox" name="notifications" ${currentSettings.notifications?'checked':''}></label><label class="setting-switch"><span><b>Online status</b><small>Show when you are active</small></span><input type="checkbox" name="online_status" ${currentSettings.online_status?'checked':''}></label><label class="setting-switch"><span><b>Allow messages</b><small>Let community members message you</small></span><input type="checkbox" name="allow_messages" ${currentSettings.allow_messages?'checked':''}></label><label>Profile visibility<select class="field" name="profile_visibility"><option value="public" ${currentSettings.profile_visibility==='public'?'selected':''}>Public</option><option value="members" ${currentSettings.profile_visibility==='members'?'selected':''}>Members only</option><option value="private" ${currentSettings.profile_visibility==='private'?'selected':''}>Private</option></select></label><button class="primary-btn">Save settings</button></form><div class="settings-extra"><button class="outline-btn" id="change-password">Change password</button><button class="outline-btn" id="manage-blocks">Manage blocked accounts</button></div>`);
  document.getElementById('settings-form').onsubmit=async e=>{e.preventDefault();const f=e.currentTarget;const payload={theme:f.elements.theme.value,notifications:f.elements.notifications.checked,online_status:f.elements.online_status.checked,allow_messages:f.elements.allow_messages.checked,profile_visibility:f.elements.profile_visibility.value};try{currentSettings=await api('/settings',{method:'PATCH',body:JSON.stringify(payload)});applyTheme();closeModal();showToast('Settings saved');}catch(err){showToast(err.message);}};
  document.getElementById('change-password').onclick=openChangePassword;
  document.getElementById('manage-blocks').onclick=openBlockList;
}
function openChangePassword() {
  showModal('Change password',`<form class="modal-form" id="password-form"><label>Current password<input class="field" type="password" name="current_password" required></label><label>New password<input class="field" type="password" name="new_password" minlength="8" required></label><div class="modal-error" id="password-error"></div><button class="primary-btn">Update password</button></form>`);
  document.getElementById('password-form').onsubmit=async e=>{e.preventDefault();const payload=Object.fromEntries(new FormData(e.currentTarget).entries());try{await api('/me/password',{method:'POST',body:JSON.stringify(payload)});closeModal();showToast('Password updated');}catch(err){document.getElementById('password-error').textContent=err.message;}};
}
async function openBlockList() {
  const [blocks,members]=await Promise.all([api('/blocks'),api('/members')]);
  showModal('Blocked accounts',`<form class="modal-form" id="block-search-form"><label>Select a member<select class="field" name="user_id" required><option value="">Choose an account…</option>${members.map(m=>`<option value="${m.id}">${esc(m.username)}</option>`).join('')}</select></label><button class="outline-btn">Block selected account</button></form><div id="block-search-results"></div><div class="modal-section-title">Blocked accounts</div><div id="blocked-list">${blocks.map(blockCard).join('')||'<div class="empty-state">Your block list is empty.</div>'}</div>`);
  document.getElementById('block-search-form').onsubmit=async e=>{e.preventDefault();const id=new FormData(e.currentTarget).get('user_id');if(!id)return;try{await api(`/blocks/${id}`,{method:'POST'});showToast('Account blocked');openBlockList();}catch(err){showToast(err.message);}};
  document.querySelectorAll('[data-unblock-user]').forEach(b=>b.onclick=async()=>{await api(`/blocks/${b.dataset.unblockUser}`,{method:'DELETE'});openBlockList();});
}
function blockCard(b) { return `<div class="member-row">${avatar(b.avatar,b.username)}<b>${esc(b.username)}</b><button class="small-outline" data-unblock-user="${b.id}">Unblock</button></div>`; }
function bindUserActions(){document.querySelectorAll('[data-open-user]').forEach(b=>{if(b.dataset.bound==='1')return;b.dataset.bound='1';b.onclick=e=>{e.stopPropagation();openPublicProfile(Number(b.dataset.openUser));};});}
async function openPublicProfile(userId){
  try{
    const profile=await api(`/users/${userId}`);
    const [posts,forums]=profile.restricted?[[],[]]:await Promise.all([api(`/posts?user_id=${userId}&limit=4`),api(`/forums?user_id=${userId}`)]);
    const relationship=profile.friend_status;
    const friendButton=profile.is_self?'':relationship==='friends'?'<button class="outline-btn" id="friend-remove">Remove friend</button>':relationship==='incoming'?'<button class="primary-btn" id="friend-accept">Accept friend request</button>':relationship==='outgoing'?'<button class="outline-btn" disabled>Request sent</button>':'<button class="primary-btn" id="friend-add">＋ Add friend</button>';
    const messageButton=profile.is_self?'':'<button class="outline-btn" id="profile-message">Message</button>'; 
    showModal(profile.is_self?'Your profile':`${esc(profile.username)}'s profile`, `<div class="public-profile"><div class="public-profile-head">${avatar(profile.avatar,profile.username,'public-profile-avatar')}<div><h3>${esc(profile.username)}</h3><p>${esc(profile.bio||'No bio yet.')}</p></div></div><div class="profile-stats public-stats"><div><b>${profile.posts_count}</b><span>Posts</span></div><div><b>${profile.forums_count}</b><span>Discussions</span></div><div><b>${profile.friends_count}</b><span>Friends</span></div></div><div class="public-profile-actions">${friendButton}${messageButton}<button class="outline-btn" id="public-posts">View posts</button></div><div class="modal-section-title">Recent posts</div>${profile.restricted?'<div class="empty-state">This member keeps their profile private. Send a friend request to see their posts and discussions.</div>':`${posts.map(p=>`<button class="public-list-item" data-public-post="${p.id}"><b>${esc(p.title)}</b><small>${esc(p.category)} · ${p.likes} likes</small></button>`).join('')||'<div class="empty-state">No public posts yet.</div>'}<div class="modal-section-title">Recent discussions</div>${forums.slice(0,4).map(f=>`<button class="public-list-item" data-public-forum="${f.id}"><b>f/${esc(f.category)}</b><small>${esc(f.body)}</small></button>`).join('')||'<div class="empty-state">No discussions yet.</div>'}`}</div>`);
    document.getElementById('friend-add')?.addEventListener('click',async()=>{try{const r=await api(`/friends/${userId}/request`,{method:'POST'});showToast(r.status==='friends'?'You are now friends':'Friend request sent');openPublicProfile(userId);}catch(e){showToast(e.message);}});
    document.getElementById('friend-accept')?.addEventListener('click',async()=>{await api(`/friends/${userId}/accept`,{method:'POST'});showToast('Friend request accepted');openPublicProfile(userId);});
    document.getElementById('friend-remove')?.addEventListener('click',async()=>{await api(`/friends/${userId}`,{method:'DELETE'});showToast('Friend removed');openPublicProfile(userId);});
    document.getElementById('profile-message')?.addEventListener('click',async()=>{try{const chat=await api('/direct-chats',{method:'POST',body:JSON.stringify({target_user_id:userId})});closeModal();await openChat(chat.id);}catch(err){showToast(err.message);}});
    document.getElementById('public-posts')?.addEventListener('click',()=>{closeModal();renderPosts(userId,`${profile.username}'s posts`);});
    document.querySelectorAll('[data-public-post]').forEach(b=>b.onclick=()=>openPostDetail(Number(b.dataset.publicPost)));
    document.querySelectorAll('[data-public-forum]').forEach(b=>b.onclick=()=>openForumDetail(Number(b.dataset.publicForum)));
  }catch(err){showToast(err.message);}
}
async function openFriendsModal(){
  const data=await api('/friends');
  const item=u=>`<div class="member-row">${profileButton(u.id,u.username,u.avatar,'inline-profile-trigger')}<button class="author-name" data-open-user="${u.id}">${esc(u.username)}</button><span>${esc(u.bio||'')}</span><button class="small-outline" data-friend-remove="${u.id}">Remove</button></div>`;
  showModal('Friends & requests',`<div class="modal-section-title">Incoming requests (${data.incoming.length})</div>${data.incoming.map(u=>`<div class="member-row">${profileButton(u.id,u.username,u.avatar,'inline-profile-trigger')}<button class="author-name" data-open-user="${u.id}">${esc(u.username)}</button><button class="small-primary" data-friend-accept="${u.id}">Accept</button></div>`).join('')||'<div class="compact-sub">No incoming requests.</div>'}<div class="modal-section-title">Your friends (${data.friends.length})</div>${data.friends.map(item).join('')||'<div class="empty-state">You do not have friends yet. Open a member profile and send a request.</div>'}<div class="modal-section-title">Sent requests (${data.outgoing.length})</div>${data.outgoing.map(u=>`<div class="member-row">${profileButton(u.id,u.username,u.avatar,'inline-profile-trigger')}<b>${esc(u.username)}</b><small>Pending</small></div>`).join('')||'<div class="compact-sub">No sent requests.</div>'}`);
  bindUserActions();
  document.querySelectorAll('[data-friend-accept]').forEach(b=>b.onclick=async()=>{await api(`/friends/${b.dataset.friendAccept}/accept`,{method:'POST'});openFriendsModal();});
  document.querySelectorAll('[data-friend-remove]').forEach(b=>b.onclick=async()=>{await api(`/friends/${b.dataset.friendRemove}`,{method:'DELETE'});openFriendsModal();});
}
async function renderNotifications() {
  const notifications=await api('/notifications');
  await api('/notifications/read-all',{method:'POST'}); updateActivityBadges();
  showModal('Notifications',notifications.map(n=>`<article class="notification-card read"><strong>${esc(n.title)}</strong><p>${esc(n.body)}</p><small>${timeAgo(n.created_at)}</small></article>`).join('')||'<div class="empty-state">No notifications yet.</div>');
}
function openSearch() {
  showModal('Search E FUN',`<form class="modal-form" id="search-form"><input class="field" name="q" placeholder="Search posts, forums, chats and people..." required><button class="primary-btn">Search</button></form><div id="search-results"></div>`);
  document.getElementById('search-form').onsubmit=async e=>{e.preventDefault();const q=new FormData(e.currentTarget).get('q');runSearch(q,true);};
}
async function runSearch(query,inModal=false) {
  const q=(query||'').trim();if(!q)return;const results=await api(`/search?q=${encodeURIComponent(q)}`);
  const html=`<div class="compact-sub result-label">POSTS (${results.posts.length})</div>${results.posts.map(p=>`<article class="notification-card"><strong>${esc(p.title)}</strong><p>${esc(p.username)} · ${esc(p.body)}</p><button class="text-action" data-search-post="${p.id}">Open post</button></article>`).join('')}<div class="compact-sub result-label">DISCUSSIONS (${results.forums.length})</div>${results.forums.map(f=>`<article class="notification-card"><strong>f/${esc(f.category)}</strong><p>${esc(f.username)} · ${esc(f.body)}</p><button class="text-action" data-search-forum="${f.id}">Open discussion</button></article>`).join('')}<div class="compact-sub result-label">CHATS (${results.chats.length})</div>${results.chats.map(c=>`<article class="notification-card"><strong>${esc(c.title)}</strong><p>${esc(c.description)}</p><button class="text-action" data-search-chat="${c.id}">View chat</button></article>`).join('')}<div class="compact-sub result-label">PEOPLE (${(results.people||[]).length})</div>${(results.people||[]).map(p=>`<div class="member-row">${profileButton(p.id,p.username,p.avatar,'inline-profile-trigger')}<button class="author-name" data-open-user="${p.id}">${esc(p.username)}</button><span>${esc(p.bio||'')}</span></div>`).join('')}`;
  if(inModal)document.getElementById('search-results').innerHTML=html;else showModal('Search results',html);
  document.querySelectorAll('[data-search-post]').forEach(b=>b.onclick=()=>openPostDetail(Number(b.dataset.searchPost)));
  document.querySelectorAll('[data-search-forum]').forEach(b=>b.onclick=()=>openForumDetail(Number(b.dataset.searchForum)));
  document.querySelectorAll('[data-search-chat]').forEach(b=>b.onclick=()=>openChatDetails(Number(b.dataset.searchChat)));
  bindUserActions();
}
async function deleteOwnPost(postId, closeDetails=true) {
  if(!confirm('Delete this post permanently?'))return;
  try { await api(`/posts/${postId}`,{method:'DELETE'}); if(closeDetails)closeModal(); showToast('Post deleted'); if(screen.querySelector('#home-posts'))await renderHome(); else await renderPosts(currentPostsUser,currentPostsTitle); }
  catch(err){showToast(err.message);}
}
async function deleteOwnForum(forumId, closeDetails=true) {
  if(!confirm('Delete this discussion and all of its replies?'))return;
  try { await api(`/forums/${forumId}`,{method:'DELETE'}); if(closeDetails)closeModal(); showToast('Discussion deleted'); if(screen.querySelector('#home-forums'))await renderHome(); else await renderForum(currentForumUser,currentForumTitle); }
  catch(err){showToast(err.message);}
}
async function deleteGroupChat(chatId) {
  if(!confirm('Delete this group chat for everyone? Its messages will also be deleted.'))return;
  try{await api(`/chats/${chatId}`,{method:'DELETE'});closeModal();showToast('Chat deleted');if(activeTab==='profile')await renderMyChats();else await renderChats();}
  catch(err){showToast(err.message);}
}
async function leaveGroupChat(chatId) {
  if(!confirm('Leave this group chat? You can join it again later.'))return;
  try{await api(`/chats/${chatId}/membership`,{method:'DELETE'});closeModal();screen.classList.remove('chat-active');nav.classList.remove('hidden');chatFilter='New';showToast('You left the chat. You can rejoin it from New chats.');await renderChats();}
  catch(err){showToast(err.message);}
}
function bindImageViewers(root=document) {
  root.querySelectorAll('[data-view-image]').forEach(button=>{
    if(button.dataset.imageBound==='1')return;
    button.dataset.imageBound='1';
    button.addEventListener('click',()=>openImageViewer(button.dataset.viewImage,button.querySelector('img')?.alt||'Image'));
  });
}
function openImageViewer(src,alt='Image') {
  showModal('Image preview',`<div class="image-lightbox-wrap"><img class="image-lightbox" src="${esc(src)}" alt="${esc(alt)}"><a class="text-action image-open-original" href="${esc(src)}" target="_blank" rel="noopener">Open original file ↗</a></div>`);
}
function activateBombMode() {
  closeModal();
  if(bombModeCleanup)bombModeCleanup();
  document.body.classList.add('bomb-mode');
  showToast('Bomb cursor armed. Click anywhere to trigger a harmless interface explosion! Press Esc to cancel.');
  let finished=false;
  const cleanup=()=>{if(finished)return;finished=true;document.body.classList.remove('bomb-mode','bomb-detonated');document.querySelectorAll('.bomb-explode').forEach(el=>{el.classList.remove('bomb-explode');el.style.removeProperty('--bomb-angle');el.style.removeProperty('--bomb-distance');});document.removeEventListener('click',detonate,true);document.removeEventListener('keydown',cancel);bombModeCleanup=null;};
  const cancel=e=>{if(e.key==='Escape'){cleanup();showToast('Chaos mode cancelled.');}};
  const detonate=e=>{
    if(e.target.closest('#modal-root'))return;
    document.removeEventListener('click',detonate,true);
    document.body.classList.add('bomb-detonated');
    const targets=[...document.querySelectorAll('#screen > *, #bottom-nav .nav-item, #screen .post-card, #screen .discussion-card, #screen .chat-mini')];
    targets.forEach(el=>{el.style.setProperty('--bomb-angle',`${Math.round(Math.random()*90-45)}deg`);el.style.setProperty('--bomb-distance',`${90+Math.round(Math.random()*240)}px`);el.classList.add('bomb-explode');});
    showToast('BOOM! Everything is intact.');
    window.setTimeout(cleanup,1800);
  };
  bombModeCleanup=cleanup;
  document.addEventListener('click',detonate,true);
  document.addEventListener('keydown',cancel);
} 

function showInfoModal(title,body){showModal(title,`<p class="info-copy">${esc(body)}</p><button class="primary-btn" style="width:100%" onclick="closeModal()">Got it</button>`);}
function showToast(message) { const t=document.createElement('div');t.textContent=message;t.className='toast';document.body.appendChild(t);setTimeout(()=>t.remove(),2600); }
function showModal(title,body) { modalRoot.innerHTML=`<div class="modal-backdrop" id="modal-backdrop"><section class="modal"><div class="modal-head"><h2>${esc(title)}</h2><button class="close-btn" id="modal-close">×</button></div>${body}</section></div>`;document.getElementById('modal-close').onclick=closeModal;document.getElementById('modal-backdrop').onclick=e=>{if(e.target.id==='modal-backdrop')closeModal();};bindImageViewers(modalRoot); }
function closeModal(){modalRoot.innerHTML='';}
async function shareLink(path) {
  const url=`${location.origin}${path}`;
  try {if(navigator.share)await navigator.share({title:'E FUN',url});else if(navigator.clipboard){await navigator.clipboard.writeText(url);showToast('Link copied');}else showToast(url);}catch{}
}
async function logout(callApi=true) { if(callApi&&token){try{await api('/auth/logout',{method:'POST'});}catch{}} token=''; screen.classList.remove('chat-active');me=null;currentSettings=null;localStorage.removeItem('efun_token');localStorage.removeItem('efun_remember_session');nav.classList.add('hidden');document.body.dataset.theme='dark';authView('welcome'); }
nav.addEventListener('click',e=>{const btn=e.target.closest('[data-tab]');if(btn)renderTab(btn.dataset.tab);});
boot();
if ('serviceWorker' in navigator) window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
