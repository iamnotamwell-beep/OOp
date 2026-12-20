from io import BytesIO


def auth_headers(client):
    response = client.post("/api/auth/login", json={"email": "demo@efun.app", "password": "Efun2026!"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_health_and_design_assets(client):
    assert client.get("/api/health").json()["status"] == "ok"
    page = client.get("/")
    assert page.status_code == 200 and "E FUN" in page.text
    for path in ["/assets/post-flower.jpg", "/assets/efun-logo-white.png", "/styles.css?v=3", "/app.js?v=3"]:
        assert client.get(path).status_code == 200


def test_demo_login_and_profile(client):
    headers = auth_headers(client)
    profile = client.get("/api/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["email"] == "demo@efun.app"
    updated = client.patch("/api/me", headers=headers, json={"username": "GrechKaUpdated", "email": "updated@example.com", "bio": "Updated bio"})
    assert updated.status_code == 200
    assert updated.json()["username"] == "GrechKaUpdated"
    assert updated.json()["email"] == "updated@example.com"


def test_register_and_duplicate_email(client):
    payload = {"username": "NewMember", "email": "new@example.com", "password": "Password123"}
    first = client.post("/api/auth/register", json=payload)
    assert first.status_code == 200
    assert first.json()["user"]["username"] == "NewMember"
    duplicate = client.post("/api/auth/register", json=payload)
    assert duplicate.status_code == 409
    mismatch = client.post("/api/auth/register", json={**payload, "email": "different@example.com", "username": "Other", "password": "short"})
    assert mismatch.status_code == 422


def test_create_post_like_comment_and_counter(client):
    headers = auth_headers(client)
    created = client.post("/api/posts", headers=headers, json={"title": "Test post", "body": "This is a test post body.", "category": "Custom Category", "image": ""})
    assert created.status_code == 201
    post_id = created.json()["id"]
    assert client.post(f"/api/posts/{post_id}/like", headers=headers).json() == {"liked": True, "likes": 1}
    assert client.post(f"/api/posts/{post_id}/like", headers=headers).json() == {"liked": False, "likes": 0}
    comment = client.post(f"/api/posts/{post_id}/comments", headers=headers, json={"body": "A test comment"})
    assert comment.status_code == 201
    posts = client.get("/api/posts?limit=100", headers=headers).json()
    assert next(item for item in posts if item["id"] == post_id)["comments"] == 1
    assert client.get(f"/api/posts/{post_id}/comments", headers=headers).json()[0]["body"] == "A test comment"


def test_forum_create_filter_like_and_threaded_replies(client):
    headers = auth_headers(client)
    created = client.post("/api/forums", headers=headers, json={"category": "My Own Category", "body": "Looking for a new campaign group."})
    assert created.status_code == 201
    forum_id = created.json()["id"]
    filtered = client.get("/api/forums?category=My%20Own%20Category", headers=headers)
    assert filtered.status_code == 200 and any(item["id"] == forum_id for item in filtered.json())
    assert client.post(f"/api/forums/{forum_id}/like", headers=headers).json()["liked"] is True
    root = client.post(f"/api/forums/{forum_id}/comments", headers=headers, json={"body": "First comment"})
    assert root.status_code == 201
    reply = client.post(f"/api/forums/{forum_id}/comments", headers=headers, json={"body": "Nested reply", "parent_id": root.json()["id"]})
    assert reply.status_code == 201
    comments = client.get(f"/api/forums/{forum_id}/comments", headers=headers).json()
    assert len(comments) == 2
    assert next(item for item in comments if item["id"] == reply.json()["id"])["parent_id"] == root.json()["id"]


def test_chat_join_info_system_message_and_regular_message(client):
    headers = auth_headers(client)
    chats = client.get("/api/chats", headers=headers).json()
    assert chats
    chat = next(item for item in chats if not item["joined"])
    detail = client.get(f"/api/chats/{chat['id']}", headers=headers)
    assert detail.status_code == 200 and "members" in detail.json()
    participants_before = detail.json()["participants"]
    joined = client.post(f"/api/chats/{chat['id']}/join", headers=headers)
    assert joined.status_code == 200 and joined.json()["joined"] is True
    chats_after = client.get("/api/chats", headers=headers).json()
    current = next(item for item in chats_after if item["id"] == chat["id"])
    assert current["participants"] == participants_before + 1
    messages = client.get(f"/api/chats/{chat['id']}/messages", headers=headers).json()
    assert any(item["is_system"] and "joined the chat" in item["body"] for item in messages)
    sent = client.post(f"/api/chats/{chat['id']}/messages", headers=headers, json={"body": "Hello, E FUN!"})
    assert sent.status_code == 201
    messages = client.get(f"/api/chats/{chat['id']}/messages", headers=headers)
    assert messages.json()[-1]["body"] == "Hello, E FUN!"


def test_create_chat_and_upload_attachment(client):
    headers = auth_headers(client)
    created = client.post("/api/chats", headers=headers, json={"title": "New Test Chat", "description": "Our own room", "category": "Test"})
    assert created.status_code == 201
    chat_id = created.json()["id"]
    png = BytesIO(b"\x89PNG\r\n\x1a\n" + b"test-payload")
    upload = client.post(f"/api/chats/{chat_id}/attachments", headers=headers, files={"file": ("tiny.png", png, "image/png")}, data={"caption": "Image attachment"})
    assert upload.status_code == 201
    messages = client.get(f"/api/chats/{chat_id}/messages", headers=headers).json()
    assert messages[-1]["attachment_name"] == "tiny.png"
    assert client.get(messages[-1]["attachment_url"]).status_code == 200


def test_settings_blocklist_and_news(client):
    headers = auth_headers(client)
    settings = client.patch("/api/settings", headers=headers, json={"theme": "light", "notifications": False, "online_status": True, "allow_messages": False, "profile_visibility": "members"})
    assert settings.status_code == 200 and settings.json()["theme"] == "light"
    assert client.get("/api/settings", headers=headers).json()["allow_messages"] is False
    people = client.get("/api/search?q=Pavel", headers=headers).json()["people"]
    assert people
    user_id = people[0]["id"]
    assert client.post(f"/api/blocks/{user_id}", headers=headers).json()["blocked"] is True
    assert any(item["id"] == user_id for item in client.get("/api/blocks", headers=headers).json())
    assert client.delete(f"/api/blocks/{user_id}", headers=headers).json()["blocked"] is False
    assert len(client.get("/api/news", headers=headers).json()) >= 3


def test_avatar_upload_and_password_change(client):
    headers = auth_headers(client)
    uploaded = client.post("/api/me/avatar", headers=headers, files={"file": ("profile.png", BytesIO(b"\x89PNG\r\n\x1a\navatar"), "image/png")})
    assert uploaded.status_code == 200
    assert uploaded.json()["avatar"].startswith("/uploads/avatar-")
    assert client.get(uploaded.json()["avatar"]).status_code == 200
    changed = client.post("/api/me/password", headers=headers, json={"current_password": "Efun2026!", "new_password": "UpdatedPass123"})
    assert changed.status_code == 200
    login = client.post("/api/auth/login", json={"email": "demo@efun.app", "password": "UpdatedPass123"})
    assert login.status_code == 200


def test_blocked_users_are_hidden_from_feed_and_search(client):
    headers = auth_headers(client)
    posts_before = client.get("/api/posts?limit=100", headers=headers).json()
    pavel_post = next(item for item in posts_before if item["username"] == "Pavel")
    pavel = next(item for item in client.get("/api/search?q=Pavel", headers=headers).json()["people"])
    assert client.post(f"/api/blocks/{pavel['id']}", headers=headers).status_code == 200
    posts_after = client.get("/api/posts?limit=100", headers=headers).json()
    assert all(item["user_id"] != pavel["id"] for item in posts_after)
    search_after = client.get("/api/search?q=Pavel", headers=headers).json()
    assert all(item["id"] != pavel["id"] for item in search_after["people"])
    assert all(item["username"] != "Pavel" for item in search_after["posts"])
    assert all(item["username"] != "Pavel" for item in search_after["forums"])
    assert pavel_post["id"] not in [item["id"] for item in posts_after]


def test_online_status_setting_affects_chat_presence(client):
    headers = auth_headers(client)
    updated = client.patch("/api/settings", headers=headers, json={"theme": "dark", "notifications": True, "online_status": False, "allow_messages": True, "profile_visibility": "private"})
    assert updated.status_code == 200
    created = client.post("/api/chats", headers=headers, json={"title": "Private presence chat", "description": "Presence test", "category": "Testing"})
    chat_id = created.json()["id"]
    detail = client.get(f"/api/chats/{chat_id}", headers=headers).json()
    assert detail["online_count"] == 0
    assert detail["members"][0]["is_online"] == 0


def test_public_profiles_and_friend_request_flow(client):
    headers = auth_headers(client)
    members = client.get('/api/members', headers=headers).json()
    pavel = next(member for member in members if member['username'] == 'Pavel')
    profile = client.get(f"/api/users/{pavel['id']}", headers=headers)
    assert profile.status_code == 200
    assert profile.json()['username'] == 'Pavel'
    assert 'email' not in profile.json()

    requested = client.post(f"/api/friends/{pavel['id']}/request", headers=headers)
    assert requested.status_code == 200
    assert requested.json()['status'] == 'friends'  # Pavel is part of the seeded demo friend list.


def test_friend_accept_and_remove_with_second_real_account(client):
    headers = auth_headers(client)
    register = client.post('/api/auth/register', json={
        'username': 'FriendTester', 'email': 'friendtester@example.com',
        'password': 'Password123', 'bio': 'A newly registered member'
    })
    assert register.status_code == 200
    friend_headers = {'Authorization': f"Bearer {register.json()['token']}"}
    assert register.json()['user']['bio'] == 'A newly registered member'
    assert register.json()['user']['avatar'] == '/assets/avatar-placeholder.svg'
    demo_user = client.get('/api/me', headers=headers).json()
    friend_request = client.post(f"/api/friends/{demo_user['id']}/request", headers=friend_headers)
    assert friend_request.status_code == 200
    incoming = client.get('/api/friends', headers=headers).json()['incoming']
    friend_id = next(item['id'] for item in incoming if item['username'] == 'FriendTester')
    accepted = client.post(f'/api/friends/{friend_id}/accept', headers=headers)
    assert accepted.json()['status'] == 'friends'
    assert client.get(f'/api/users/{friend_id}', headers=headers).json()['friend_status'] == 'friends'
    removed = client.delete(f'/api/friends/{friend_id}', headers=headers)
    assert removed.json()['status'] == 'none'


def test_media_upload_for_post_and_chat_creation(client):
    headers = auth_headers(client)
    image = BytesIO(b'\x89PNG\r\n\x1a\nimage-payload')
    upload = client.post('/api/media/upload', headers=headers, files={'file': ('post.png', image, 'image/png')})
    assert upload.status_code == 201
    image_url = upload.json()['url']
    assert client.get(image_url).status_code == 200
    post = client.post('/api/posts', headers=headers, json={
        'title': 'Uploaded image post', 'body': 'This uses a file upload, not a pasted URL.',
        'category': 'Art', 'image': image_url
    })
    assert post.status_code == 201
    posts = client.get('/api/posts?limit=100', headers=headers).json()
    assert next(item for item in posts if item['id'] == post.json()['id'])['image'] == image_url
    chat = client.post('/api/chats', headers=headers, json={
        'title': 'Uploaded cover chat', 'description': 'A chat with a locally uploaded cover',
        'category': 'Art', 'cover': image_url
    })
    assert chat.status_code == 201
    detail = client.get(f"/api/chats/{chat.json()['id']}", headers=headers).json()
    assert detail['cover'] == image_url


def test_notification_read_all_clears_unread_badge(client):
    headers = auth_headers(client)
    initial = client.get('/api/notifications/unread-count', headers=headers).json()['unread']
    assert initial >= 1
    assert client.post('/api/notifications/read-all', headers=headers).status_code == 200
    assert client.get('/api/notifications/unread-count', headers=headers).json()['unread'] == 0


def test_register_does_not_assign_seed_avatar_or_description(client):
    registered = client.post('/api/auth/register', json={
        'username': 'CleanProfile', 'email': 'clean@example.com', 'password': 'Password123'
    })
    assert registered.status_code == 200
    user = registered.json()['user']
    assert user['bio'] == ''
    assert user['avatar'] == '/assets/avatar-placeholder.svg'


def test_private_profile_becomes_visible_after_friend_request_is_accepted(client):
    demo_headers = auth_headers(client)
    signup = client.post('/api/auth/register', json={
        'username': 'PrivateMember', 'email': 'private.member@example.com',
        'password': 'Password123', 'bio': 'Only friends can see my posts.'
    })
    assert signup.status_code == 200
    private_headers = {'Authorization': f"Bearer {signup.json()['token']}"}
    target_id = signup.json()['user']['id']
    created = client.post('/api/posts', headers=private_headers, json={
        'title': 'Friends-only note', 'body': 'This should be hidden until the request is accepted.', 'category': 'Personal'
    })
    assert created.status_code == 201
    settings = client.patch('/api/settings', headers=private_headers, json={
        'theme': 'system', 'notifications': True, 'online_status': True,
        'allow_messages': True, 'profile_visibility': 'private'
    })
    assert settings.status_code == 200

    hidden_profile = client.get(f'/api/users/{target_id}', headers=demo_headers).json()
    assert hidden_profile['restricted'] is True
    assert hidden_profile['posts_count'] == 0
    assert client.get(f'/api/posts?user_id={target_id}', headers=demo_headers).status_code == 403

    requested = client.post(f'/api/friends/{target_id}/request', headers=demo_headers)
    assert requested.status_code == 200 and requested.json()['status'] == 'outgoing'
    demo_user_id = client.get('/api/me', headers=demo_headers).json()['id']
    accepted = client.post(f'/api/friends/{demo_user_id}/accept', headers=private_headers)
    assert accepted.status_code == 200
    visible_profile = client.get(f'/api/users/{target_id}', headers=demo_headers).json()
    assert visible_profile['restricted'] is False
    assert visible_profile['posts_count'] == 1
    assert client.get(f'/api/posts?user_id={target_id}', headers=demo_headers).status_code == 200


def test_member_picker_excludes_self_and_blocked_accounts(client):
    headers = auth_headers(client)
    me_id = client.get('/api/me', headers=headers).json()['id']
    members = client.get('/api/members', headers=headers).json()
    assert members
    assert all(member['id'] != me_id for member in members)
    target_id = members[0]['id']
    assert client.post(f'/api/blocks/{target_id}', headers=headers).status_code == 200
    remaining = client.get('/api/members', headers=headers).json()
    assert all(member['id'] != target_id for member in remaining)


def test_first_run_has_active_demo_community(client):
    headers = auth_headers(client)
    posts = client.get('/api/posts?limit=100', headers=headers).json()
    forums = client.get('/api/forums', headers=headers).json()
    chats = client.get('/api/chats', headers=headers).json()
    people = client.get('/api/members', headers=headers).json()
    assert len(posts) >= 10
    assert len(forums) >= 10
    assert len(chats) >= 8
    assert len(people) >= 8
    assert any(post['likes'] > 0 and post['comments'] > 0 for post in posts)
    assert any(chat['participants'] >= 3 for chat in chats)


def test_owners_can_delete_posts_and_own_comments_only(client):
    owner_headers = auth_headers(client)
    created = client.post('/api/posts', headers=owner_headers, json={
        'title': 'Temporary post', 'body': 'This post will be removed.', 'category': 'Testing'
    })
    post_id = created.json()['id']
    comment = client.post(f'/api/posts/{post_id}/comments', headers=owner_headers, json={'body': 'My own comment'})
    comment_id = comment.json()['id']
    assert client.delete(f'/api/posts/{post_id}/comments/{comment_id}', headers=owner_headers).status_code == 200
    assert client.get(f'/api/posts/{post_id}/comments', headers=owner_headers).json() == []

    second = client.post('/api/auth/register', json={
        'username': 'PostOwnerTester', 'email': 'postowner@example.com', 'password': 'Password123'
    })
    second_headers = {'Authorization': f"Bearer {second.json()['token']}"}
    assert client.delete(f'/api/posts/{post_id}', headers=second_headers).status_code == 403
    assert client.delete(f'/api/posts/{post_id}', headers=owner_headers).status_code == 200
    assert all(item['id'] != post_id for item in client.get('/api/posts', headers=owner_headers).json())


def test_owners_can_delete_forums_and_own_thread_comments_only(client):
    owner_headers = auth_headers(client)
    created = client.post('/api/forums', headers=owner_headers, json={
        'category': 'Temporary', 'body': 'A temporary discussion for deletion tests.'
    })
    forum_id = created.json()['id']
    root = client.post(f'/api/forums/{forum_id}/comments', headers=owner_headers, json={'body': 'Root reply'})
    child = client.post(f'/api/forums/{forum_id}/comments', headers=owner_headers, json={
        'body': 'Nested reply', 'parent_id': root.json()['id']
    })
    assert client.delete(f"/api/forums/{forum_id}/comments/{root.json()['id']}", headers=owner_headers).status_code == 200
    assert client.get(f'/api/forums/{forum_id}/comments', headers=owner_headers).json() == []
    assert client.delete(f'/api/forums/{forum_id}', headers=owner_headers).status_code == 200
    assert client.get(f'/api/forums/{forum_id}', headers=owner_headers).status_code == 404


def test_group_chat_can_be_left_and_rejoined_with_system_events(client):
    headers = auth_headers(client)
    created = client.post('/api/chats', headers=headers, json={
        'title': 'Leave and return', 'description': 'Membership lifecycle test', 'category': 'Testing'
    })
    chat_id = created.json()['id']
    assert client.get(f'/api/chats/{chat_id}', headers=headers).json()['joined'] is True
    left = client.delete(f'/api/chats/{chat_id}/membership', headers=headers)
    assert left.status_code == 200 and left.json()['left'] is True
    detail_after_leave = client.get(f'/api/chats/{chat_id}', headers=headers).json()
    assert detail_after_leave['joined'] is False
    assert client.get(f'/api/chats/{chat_id}/messages', headers=headers).status_code == 403
    rejoined = client.post(f'/api/chats/{chat_id}/join', headers=headers)
    assert rejoined.status_code == 200 and rejoined.json()['joined'] is True
    messages = client.get(f'/api/chats/{chat_id}/messages', headers=headers).json()
    assert any('left the chat' in item['body'] for item in messages if item['is_system'])
    assert any('joined the chat' in item['body'] for item in messages if item['is_system'])


def test_only_chat_creator_can_delete_group_chat(client):
    owner_headers = auth_headers(client)
    created = client.post('/api/chats', headers=owner_headers, json={'title': 'Owned room', 'category': 'Testing'})
    chat_id = created.json()['id']
    second = client.post('/api/auth/register', json={
        'username': 'ChatDeleteTester', 'email': 'chatdelete@example.com', 'password': 'Password123'
    })
    second_headers = {'Authorization': f"Bearer {second.json()['token']}"}
    assert client.delete(f'/api/chats/{chat_id}', headers=second_headers).status_code == 403
    assert client.delete(f'/api/chats/{chat_id}', headers=owner_headers).status_code == 200
    assert client.get(f'/api/chats/{chat_id}', headers=owner_headers).status_code == 404


def test_private_direct_chats_are_separate_and_only_visible_to_members(client):
    owner_headers = auth_headers(client)
    register = client.post('/api/auth/register', json={
        'username': 'DirectFriend', 'email': 'directfriend@example.com', 'password': 'Password123'
    })
    friend_headers = {'Authorization': f"Bearer {register.json()['token']}"}
    friend_id = register.json()['user']['id']
    created = client.post('/api/direct-chats', headers=owner_headers, json={'target_user_id': friend_id})
    assert created.status_code == 201
    chat_id = created.json()['id']
    assert created.json()['chat_type'] == 'direct'
    assert created.json()['is_direct'] is True
    assert created.json()['joined'] is True
    all_chats = client.get('/api/chats', headers=owner_headers).json()
    assert any(item['id'] == chat_id and item['chat_type'] == 'direct' for item in all_chats)
    sent = client.post(f'/api/chats/{chat_id}/messages', headers=owner_headers, json={'body': 'Hello privately'})
    assert sent.status_code == 201
    friend_messages = client.get(f'/api/chats/{chat_id}/messages', headers=friend_headers)
    assert friend_messages.status_code == 200
    assert friend_messages.json()[-1]['body'] == 'Hello privately'

    outsider = client.post('/api/auth/register', json={
        'username': 'DirectOutsider', 'email': 'directoutsider@example.com', 'password': 'Password123'
    })
    outsider_headers = {'Authorization': f"Bearer {outsider.json()['token']}"}
    assert client.get(f'/api/chats/{chat_id}', headers=outsider_headers).status_code == 404
    assert client.get(f'/api/chats/{chat_id}/messages', headers=outsider_headers).status_code == 403


def test_leaving_last_member_updates_count_and_demo_has_separate_direct_messages(client):
    headers = auth_headers(client)
    chats = client.get('/api/chats', headers=headers).json()
    direct = [chat for chat in chats if chat['chat_type'] == 'direct']
    assert len(direct) >= 2
    assert all(chat['is_direct'] and chat['joined'] for chat in direct)

    created = client.post('/api/chats', headers=headers, json={'title': 'Empty after leave', 'category': 'Testing'})
    chat_id = created.json()['id']
    assert client.delete(f'/api/chats/{chat_id}/membership', headers=headers).json()['left'] is True
    detail = client.get(f'/api/chats/{chat_id}', headers=headers).json()
    assert detail['joined'] is False
    assert detail['participants'] == 0
    assert client.post(f'/api/chats/{chat_id}/join', headers=headers).json()['joined'] is True
    assert client.get(f'/api/chats/{chat_id}', headers=headers).json()['participants'] == 1


def test_group_invitation_policy_creator_admins_and_any_member(client):
    owner_login = auth_headers(client)
    admin_signup = client.post('/api/auth/register', json={
        'username': 'PolicyAdmin', 'email': 'policy.admin@example.com', 'password': 'Password123'
    })
    member_signup = client.post('/api/auth/register', json={
        'username': 'PolicyMember', 'email': 'policy.member@example.com', 'password': 'Password123'
    })
    invitee_signup = client.post('/api/auth/register', json={
        'username': 'PolicyInvitee', 'email': 'policy.invitee@example.com', 'password': 'Password123'
    })
    outsider_signup = client.post('/api/auth/register', json={
        'username': 'PolicyOutsider', 'email': 'policy.outsider@example.com', 'password': 'Password123'
    })
    admin_headers = {'Authorization': f"Bearer {admin_signup.json()['token']}"}
    member_headers = {'Authorization': f"Bearer {member_signup.json()['token']}"}
    invitee_id = invitee_signup.json()['user']['id']
    outsider_id = outsider_signup.json()['user']['id']

    created = client.post('/api/chats', headers=owner_login, json={
        'title': 'Policy permissions room', 'category': 'Testing', 'invite_policy': 'creator'
    })
    assert created.status_code == 201
    chat_id = created.json()['id']

    # Members cannot invite while the room is creator-only.
    assert client.post(f'/api/chats/{chat_id}/join', headers=admin_headers).status_code == 200
    assert client.post(f'/api/chats/{chat_id}/join', headers=member_headers).status_code == 200
    assert client.get(f'/api/chats/{chat_id}/inviteable-users', headers=admin_headers).status_code == 403
    assert client.post(f'/api/chats/{chat_id}/invites', headers=admin_headers, json={'user_id': invitee_id}).status_code == 403

    # Only the creator can change policy or appoint admins.
    assert client.patch(f'/api/chats/{chat_id}/invite-policy', headers=admin_headers, json={'invite_policy': 'admins'}).status_code == 403
    assert client.patch(f'/api/chats/{chat_id}/members/{admin_signup.json()["user"]["id"]}/role', headers=admin_headers, json={'role': 'admin'}).status_code == 403
    assert client.patch(f'/api/chats/{chat_id}/invite-policy', headers=owner_login, json={'invite_policy': 'admins'}).status_code == 200

    # A regular member remains unable to invite; an appointed admin can.
    assert client.post(f'/api/chats/{chat_id}/invites', headers=admin_headers, json={'user_id': invitee_id}).status_code == 403
    assert client.patch(f'/api/chats/{chat_id}/members/{admin_signup.json()["user"]["id"]}/role', headers=owner_login, json={'role': 'admin'}).status_code == 200
    invite_response = client.post(f'/api/chats/{chat_id}/invites', headers=admin_headers, json={'user_id': invitee_id})
    assert invite_response.status_code == 201 and invite_response.json()['invited'] is True
    assert any(m['id'] == invitee_id for m in client.get(f'/api/chats/{chat_id}', headers=owner_login).json()['members'])
    assert client.get(f'/api/chats/{chat_id}/inviteable-users', headers=admin_headers).status_code == 200

    # With members policy, any current member is permitted to invite.
    assert client.patch(f'/api/chats/{chat_id}/invite-policy', headers=owner_login, json={'invite_policy': 'members'}).status_code == 200
    assert client.post(f'/api/chats/{chat_id}/invites', headers=member_headers, json={'user_id': outsider_id}).status_code == 201
    assert client.post(f'/api/chats/{chat_id}/invites', headers=member_headers, json={'user_id': outsider_id}).status_code == 409

    # A private one-to-one thread can never be expanded into a group.
    direct = client.post('/api/direct-chats', headers=owner_login, json={'target_user_id': outsider_id})
    assert direct.status_code == 201
    direct_id = direct.json()['id']
    assert client.post(f'/api/chats/{direct_id}/invites', headers=owner_login, json={'user_id': invitee_id}).status_code == 400
    assert client.patch(f'/api/chats/{direct_id}/invite-policy', headers=owner_login, json={'invite_policy': 'members'}).status_code == 400


def test_chat_creation_returns_owner_and_invitation_metadata(client):
    headers = auth_headers(client)
    created = client.post('/api/chats', headers=headers, json={
        'title': 'Admin controlled', 'category': 'Testing', 'invite_policy': 'admins'
    })
    assert created.status_code == 201
    details = client.get(f"/api/chats/{created.json()['id']}", headers=headers).json()
    assert details['is_owner'] is True
    assert details['member_role'] == 'creator'
    assert details['can_invite'] is True
    assert details['can_manage_invites'] is True
    assert details['invite_policy'] == 'admins'
    assert details['members'][0]['role'] == 'creator'
