import json

import app as app_module
from app import Category, ContentRequest, Post, User, app, db


def create_user(*, username="usuario", plan="free", role="user"):
    with app.app_context():
        user = User(
            username=username,
            email=f"{username}@example.test",
            password_hash="not-used-in-tests",
            plan=plan,
            role=role,
            is_active=True,
        )
        db.session.add(user)
        db.session.commit()
        return user.id


def login(client, user_id):
    with client.session_transaction() as session:
        session.clear()
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def test_homepage_and_post_expose_technical_seo(client):
    with app.app_context():
        category = Category(name="BIOS", slug="bios", is_active=True, is_visible=True)
        post = Post(
            title="BIOS Lenovo LA-K091P",
            content="Arquivo de BIOS para consulta técnica.",
            download_link="https://example.test/bios.bin",
            category_rel=category,
            category_str="BIOS",
            slug="bios-lenovo-la-k091p",
            model="IdeaPad 3",
            board_code="LA-K091P",
            verification_status="verified",
            sha256="a" * 64,
            is_active=True,
        )
        db.session.add_all([category, post])
        db.session.commit()
        post_slug = post.slug

    home = client.get("/")
    assert home.status_code == 200
    assert "Encontre o arquivo certo para o reparo!" in home.get_data(as_text=True)
    assert "application/ld+json" in home.get_data(as_text=True)

    detail = client.get(f"/bios/{post_slug}")
    body = detail.get_data(as_text=True)
    assert detail.status_code == 200
    assert "LA-K091P" in body
    assert "a" * 64 in body
    assert 'rel="canonical"' in body
    assert "TechArticle" in body


def test_public_seo_uses_canonical_urls_and_indexing_directives(client):
    with app.app_context():
        category = Category(name="BIOS Técnica", slug="bios-tecnica", is_active=True, is_visible=True)
        post = Post(
            title="BIOS canônica",
            content="Conteúdo técnico.",
            download_link="https://example.test/bios.bin",
            category_rel=category,
            category_str=category.name,
            slug="bios-canonica",
            tags="NE5532",
            is_active=True,
        )
        db.session.add_all([category, post])
        db.session.commit()

    legacy_home = client.get('/home')
    assert legacy_home.status_code == 301
    assert legacy_home.headers['Location'].endswith('/')

    # An out-of-range page is not a public document for indexing.
    paginated_home = client.get('/?page=999999')
    assert paginated_home.status_code == 404

    # /pesquisa sem termo redireciona para a home: a busca não pode apontar canonical para lá.
    assert client.get('/pesquisa').status_code == 302
    search_body = client.get('/pesquisa?q=bios').get_data(as_text=True)
    assert 'name="robots" content="noindex,follow"' in search_body
    assert 'rel="canonical"' not in search_body

    tagged_body = client.get('/bios-tecnica/bios-canonica').get_data(as_text=True)
    assert '<link rel="canonical" href="https://mundodainformatica.com/bios-tecnica/bios-canonica">' in tagged_body
    assert 'href="/pesquisa?q=NE5532" class="tag-item" rel="nofollow"' in tagged_body

    category_alias = client.get('/categoria/BIOS%20T%C3%A9cnica')
    assert category_alias.status_code == 301
    assert category_alias.headers['Location'].endswith('/categoria/bios-tecnica')

    wrong_post_category = client.get('/categoria-incorreta/bios-canonica')
    assert wrong_post_category.status_code == 301
    assert wrong_post_category.headers['Location'].endswith('/bios-tecnica/bios-canonica')


def test_faq_category_links_point_to_canonical_urls(client):
    with app.app_context():
        category = Category(name="BIOS", slug="bios", is_active=True, is_visible=True)
        hidden = Category(name="Drivers", slug="drivers", is_active=True, is_visible=False)
        post = Post(
            title="BIOS FAQ",
            content="Conteúdo técnico.",
            download_link="https://example.test/bios.bin",
            category_rel=category,
            category_str=category.name,
            slug="bios-faq",
            is_active=True,
        )
        db.session.add_all([category, hidden, post])
        db.session.commit()

    body = client.get("/faq").get_data(as_text=True)
    assert 'href="/categoria/bios"' in body
    assert 'href="/categoria/BIOS"' not in body
    assert '/categoria/drivers' not in body
    assert '/categoria/Cursos' not in body

    linked = client.get("/categoria/bios")
    assert linked.status_code == 200


def test_post_detail_uses_one_standard_notice_and_unframed_multi_downloads(client):
    with app.app_context():
        category = Category(name="BIOS", slug="bios", is_active=True, is_visible=True)
        post = Post(
            title="BIOS e EC",
            content="Conteúdo técnico.",
            download_link="https://example.test/bios.bin",
            category_rel=category,
            category_str="BIOS",
            slug="bios-e-ec",
            custom_metadata=json.dumps({
                'download_files': [
                    {'type': 'BIOS', 'url': 'https://example.test/bios.bin', 'size': '4 MB'},
                    {'type': 'EC', 'url': 'https://example.test/ec.bin', 'size': '256 KB'},
                ]
            }),
            is_active=True,
        )
        db.session.add_all([category, post])
        db.session.commit()

    body = client.get('/bios/bios-e-ec').get_data(as_text=True)
    assert body.count('Miniatura ilustrativa') == 1
    assert body.count('<strong>Atenção:</strong>') == 1
    assert body.count('class="multi-file-item"') == 2
    assert 'Os arquivos são baixados individualmente' in body


def test_home_search_copy_and_footer_year(client):
    body = client.get("/").get_data(as_text=True)
    current_year = app_module.datetime.now(app_module.BRAZIL_TZ).year

    assert "Encontre o arquivo certo para o reparo!" in body
    assert "BIOS, EC, BoardView, esquemas e recursos técnicos organizados por modelo e placa." in body
    assert "Busca por modelo e placa" not in body
    assert "Recursos técnicos centralizados" not in body
    assert "Histórico conforme seu plano" not in body
    assert f'data-current-year>{current_year}</span>' in body


def test_content_requests_reuses_faq_visual_standard(client):
    faq_body = client.get("/faq").get_data(as_text=True)
    requests_body = client.get("/solicitacoes").get_data(as_text=True)

    assert 'class="faq-hero"' in faq_body
    assert 'class="faq-hero request-hero"' in requests_body
    assert 'id="faq-css"' in requests_body


def test_feature_modal_controller_is_available_from_first_page_load(client):
    home_body = client.get("/").get_data(as_text=True)
    categories_body = client.get("/categorias").get_data(as_text=True)

    expected_script = 'static/js/feature-modals.js'
    assert expected_script in home_body
    assert 'data-static-base-script="true"' in home_body
    assert 'class="feature-item" data-feature="verified"' in categories_body
    assert 'id="feature-modal"' in categories_body


def test_vip_modal_and_persistent_dark_theme_survive_dynamic_navigation(client):
    free_user = create_user(username='modal_free_user', plan='free')
    login(client, free_user)
    body = client.get('/').get_data(as_text=True)
    assert 'data-vip-access="locked"' in body
    assert '__vipAccessHandlerBound' in body
    assert 'public-theme.js' in body
    assert 'dark-mode.css' in body

    dynamic_script = client.get('/static/js/dynamic-loading.js').get_data(as_text=True)
    assert "navigation: doc.querySelector('#primary-navigation')" in dynamic_script


def test_anonymous_suggestion_is_stored(client):
    response = client.post(
        "/solicitacoes",
        data={
            "request_type": "suggestion",
            "title": "Esquema LA-K091P",
            "board_code": "LA-K091P",
            "requester_name": "Pessoa Técnica",
            "requester_email": "pessoa@example.test",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        request_item = ContentRequest.query.one()
        assert request_item.request_type == "suggestion"
        assert request_item.priority == 0


def test_only_vip_can_create_priority_request(client):
    free_user = create_user(username="free-user", plan="free")
    login(client, free_user)
    response = client.post(
        "/solicitacoes",
        data={"request_type": "vip_priority", "title": "BIOS rara"},
    )
    assert response.status_code == 302
    with app.app_context():
        assert ContentRequest.query.count() == 0

    vip_user = create_user(username="vip-user", plan="vip")
    login(client, vip_user)
    response = client.post(
        "/solicitacoes",
        data={"request_type": "vip_priority", "title": "BIOS rara"},
    )
    assert response.status_code == 302
    with app.app_context():
        request_item = ContentRequest.query.one()
        assert request_item.user_id == vip_user
        assert request_item.priority == 100


def test_admin_requests_page_is_protected(client):
    response = client.get("/admin/solicitacoes")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_hidden_category_is_not_publicly_addressable(client):
    with app.app_context():
        db.session.add(Category(name="Interna", slug="interna", is_active=True, is_visible=False))
        db.session.commit()

    assert client.get("/categoria/interna").status_code == 404


def test_empty_active_category_obeys_public_and_menu_controls(client):
    with app.app_context():
        db.session.add_all([
            Category(
                name="Sem posts pública",
                slug="sem-posts-publica",
                is_active=True,
                is_visible=True,
                show_in_menu=True,
            ),
            Category(
                name="Sem posts interna",
                slug="sem-posts-interna",
                is_active=True,
                is_visible=False,
                show_in_menu=True,
            ),
        ])
        db.session.commit()

    body = client.get("/").get_data(as_text=True)
    assert "Sem posts pública" in body
    assert "/categoria/sem-posts-publica" in body
    assert "Sem posts interna" not in body

    categories_body = client.get("/categorias").get_data(as_text=True)
    assert "Sem posts pública" in categories_body
    assert "/categoria/sem-posts-publica" in categories_body
    assert "Sem posts interna" not in categories_body


def test_platform_stats_render_even_when_all_values_are_zero(client):
    body = client.get("/sobre").get_data(as_text=True)
    assert "Dados da plataforma" in body
    assert "Downloads Realizados" in body
    assert "Usuários<br>Ativos" in body
    assert "Posts<br>Disponíveis" in body
    assert "Inscritos Newsletter" in body


def test_non_vip_priority_option_is_locked_in_ui(client):
    body = client.get("/solicitacoes").get_data(as_text=True)
    assert 'id="vipRequestLocked"' in body
    assert 'data-request-locked="true"' in body
    assert 'aria-disabled="true"' in body
    assert "Somente VIP" in body
    assert 'name="request_type" id="requestTypeInput" value="suggestion"' in body


def test_vip_request_types_are_dynamic_tabs(client):
    vip_user = create_user(username="vip-tabs", plan="vip")
    login(client, vip_user)

    body = client.get("/solicitacoes").get_data(as_text=True)
    assert 'data-request-type="suggestion" role="tab"' in body
    assert 'data-request-type="vip_priority" role="tab"' in body
    assert 'href="/solicitacoes?type=vip_priority"' not in body
    assert "input.value = requestType" in body
    assert "disclaimer.hidden = requestType !== 'vip_priority'" in body


def test_request_category_dropdown_uses_configured_category_icons(client):
    with app.app_context():
        db.session.add(Category(
            name="BIOS",
            slug="bios",
            icon="fas fa-microchip",
            is_active=True,
            is_visible=True,
        ))
        db.session.commit()

    body = client.get("/solicitacoes").get_data(as_text=True)
    assert '<option value="BIOS" data-icon="fas fa-microchip">BIOS</option>' in body
    assert '<option value="" data-icon="fas fa-folder-open">' in body


def test_download_actions_are_available_on_most_downloaded_and_related_cards(client):
    with app.app_context():
        category = Category(name="BIOS", slug="bios", icon="fas fa-microchip")
        primary = Post(
            title="BIOS principal",
            content="Arquivo principal.",
            download_link="https://files.example.test/principal.bin",
            category_rel=category,
            category_str="BIOS",
            downloads=12,
            is_active=True,
        )
        related = Post(
            title="BIOS relacionado",
            content="Arquivo relacionado.",
            download_link="https://files.example.test/relacionado.bin",
            category_rel=category,
            category_str="BIOS",
            downloads=8,
            is_active=True,
        )
        db.session.add_all([category, primary, related])
        db.session.commit()
        primary_id = primary.id
        related_id = related.id

    home_body = client.get("/").get_data(as_text=True)
    assert 'class="btn btn-download download-btn most-used-download-btn"' in home_body
    assert f'href="/download/{primary_id}"' in home_body

    detail_body = client.get(f"/post/{primary_id}").get_data(as_text=True)
    assert 'class="btn btn-download download-btn related-post-download-btn"' in detail_body
    assert f'href="/download/{related_id}"' in detail_body


def test_category_cta_search_and_suggestion_buttons_have_distinct_shared_sizing(client):
    body = client.get("/categorias").get_data(as_text=True)
    assert "cta-search-button" in body
    assert "cta-suggestion-button" in body

    css = client.get("/static/css/category.css").get_data(as_text=True)
    assert ".category-cta .cta-buttons .btn-gradient" in css
    assert "font-size: 0.95rem" in css
    assert ".category-cta .cta-buttons .cta-search-button" in css
    assert ".category-cta .cta-buttons .cta-suggestion-button" in css


def test_catalog_pagination_exposes_crawlable_links(client):
    with app.app_context():
        category = Category(name="BIOS", slug="bios", is_active=True, is_visible=True)
        db.session.add(category)
        for i in range(10):
            db.session.add(Post(title=f"BIOS teste {i}", content="Recurso técnico",
                download_link="https://example.test/bios.bin", category_rel=category,
                category_str="BIOS", slug=f"bios-teste-{i}", is_active=True))
        db.session.commit()
    for path in ["/", "/posts", "/categoria/bios"]:
        response = client.get(path)
        assert response.status_code == 200
        assert f'href="{path}?page=2"' in response.get_data(as_text=True)
    assert client.get("/home?page=2").headers["Location"].endswith("/?page=2")
    assert client.get("/categoria/bios?page=2").status_code == 200


def test_public_thumbnail_only_transforms_versioned_cloudinary_images():
    original = 'https://res.cloudinary.com/demo/image/upload/v123/posts/example.jpg'
    assert app_module.optimize_public_thumbnail(original, 160) == 'https://res.cloudinary.com/demo/image/upload/c_limit,w_160,q_auto,f_auto/v123/posts/example.jpg'
    assert app_module.optimize_public_thumbnail('/static/images/default.jpg') == '/static/images/default.jpg'
    assert app_module.optimize_public_thumbnail('https://example.test/image.jpg') == 'https://example.test/image.jpg'


def test_home_hero_has_server_rendered_lines(client):
    body = client.get('/').get_data(as_text=True)
    assert 'class="hero-line hero-line-3d"' in body
    assert 'aria-label="Encontre o arquivo certo para o reparo!"' in body


def test_admin_has_unlimited_entitlements_without_paid_subscription(client):
    uid = create_user(username="admin_unlimited_test", plan="free", role="admin")
    with app.app_context():
        user = db.session.get(User, uid)
        user.active_sessions = 100
        user.weekly_downloads = 100
        user.custom_weekly_limit = 1
        db.session.commit()
        entitlements = app_module.get_plan_entitlements(user)
        assert entitlements["download_period"] == "unlimited"
        assert entitlements["device_limit"] is None
        assert entitlements["favorites_limit"] is None
        assert entitlements["comments_limit"] is None
        assert entitlements["download_history_access"]
        assert entitlements["download_history_limit"] is None
        assert app_module.check_user_download_limit(user)[0]
        assert app_module.check_device_limit(user)[0]
        assert app_module.can_request_specific_content(user)
        assert app_module._can_user_write_public_chat(user)
        assert user.plan == "free"
    login(client, uid)
    permissions = client.get("/api/user/permissions").get_json()
    assert permissions["downloads"]["remaining"] == "ilimitado"
    assert permissions["devices"]["limit"] == "ilimitado"
    assert permissions["vip_area"]
    assert client.get("/area-vip").status_code == 200
    assert "Acesso administrativo ilimitado" in client.get("/planos").get_data(as_text=True)
    regular_uid = create_user(username="regular_entitlement_test", plan="free")
    login(client, regular_uid)
    regular = client.get("/api/user/permissions").get_json()
    assert regular["downloads"]["limit"] == 1
    assert regular["devices"]["limit"] == 1
    assert not regular["vip_area"]
    assert client.get("/area-vip").status_code == 302


def test_seo_sitemap_titles_and_social_image(client):
    from app import Subcategory

    with app.app_context():
        category = Category(name="BIOS", slug="bios", is_active=True, is_visible=True)
        db.session.add(category)
        db.session.flush()
        sub = Subcategory(category_id=category.id, name="BIOS Notebook", slug="bios-notebook", is_active=True, is_visible=True)
        empty_sub = Subcategory(category_id=category.id, name="BIOS Servidor", slug="bios-servidor", is_active=True, is_visible=True)
        db.session.add_all([sub, empty_sub])
        db.session.flush()
        post = Post(
            title="Acer Aspire E1-510 (Z5WE3 LA-A621P - Rev 1.0) [W25Q64F]",
            content="Conteúdo técnico.",
            download_link="https://example.test/bios.bin",
            category_rel=category,
            category_str=category.name,
            subcategory_id=sub.id,
            slug="acer-aspire-e1-510",
            is_active=True,
        )
        db.session.add(post)
        db.session.commit()
        with app.test_request_context():
            post_path = app_module._post_public_path(post)

    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    assert "/subcategoria/bios-notebook</loc>" in sitemap
    assert "/subcategoria/bios-servidor" not in sitemap
    assert "/solicitacoes</loc>" in sitemap

    post_body = client.get(post_path).get_data(as_text=True)
    title = post_body.split("<title>", 1)[1].split("</title>", 1)[0]
    assert "| Mundo da Informática" not in title
    description = post_body.split('<meta name="description" content="', 1)[1].split('"', 1)[0]
    assert len(description) <= 163

    title_body = post_body.split("<title>", 1)[1].split("</title>", 1)[0]
    # Preserve the equipment, board and chip identifiers instead of hard truncation.
    assert "LA-A621P" in title_body
    assert "W25Q64F" in title_body
    assert "Acer Aspire E1-510" in title_body
    assert "BIOS" in title_body
    assert len(description) <= 160

    full_sub = client.get("/subcategoria/bios-notebook").get_data(as_text=True)
    assert 'name="robots" content="index,follow' in full_sub
    empty_sub_body = client.get("/subcategoria/bios-servidor").get_data(as_text=True)
    assert 'name="robots" content="noindex,follow"' in empty_sub_body

    home = client.get("/").get_data(as_text=True)
    assert 'property="og:image"' in home and "/static/images/og-default.png" in home
    assert 'name="twitter:card" content="summary_large_image"' in home


def test_admin_seo_preview_and_stable_urls(client):
    import html
    admin_id = create_user(username='seo-admin', role='admin')
    login(client, admin_id)
    with app.app_context():
        category = Category(name='BIOS', slug='bios', is_active=True, is_visible=True)
        other = Category(name='Firmware', slug='firmware', is_active=True, is_visible=True)
        db.session.add_all([category, other])
        db.session.flush()
        category_id, other_id = category.id, other.id
        post = Post(title='BIOS Lenovo E430C', content='<p>Arquivo técnico BIN.</p>',
                    category_id=category_id, category_str='BIOS', slug='lenovo-e430c',
                    download_link='https://example.test/bios.bin', is_active=True,
                    model='E430C', board_code='LA-8131P', seo_title='BIOS Lenovo personalizada',
                    seo_description='Descrição personalizada')
        db.session.add(post)
        db.session.commit()
        post_id = post.id
    assert client.get('/admin/posts').status_code == 200
    assert client.get('/admin/posts/seo-audit').status_code == 200
    data = {'post_id': post_id, 'category_id': category_id, 'title': 'BIOS Lenovo revisada',
            'content': '<p>Arquivo técnico BIN.</p>', 'download_link': 'https://example.test/bios.bin',
            'is_active': 'true', 'featured': 'false', 'seo_title': '', 'seo_description': ''}
    preview = client.post('/admin/posts/seo-preview', data=data)
    assert preview.status_code == 200
    meta = preview.get_json()
    assert meta['title_auto'] and meta['description_auto']
    assert 'LA-8131P' in meta['title']
    assert meta['url'].endswith('/bios/lenovo-e430c')
    # Legacy or partial edit requests cannot erase custom overrides.
    partial = {k: v for k, v in data.items() if k not in ('seo_title', 'seo_description')}
    assert client.post(f'/admin/posts/{post_id}/update', data=partial).get_json()['success']
    with app.app_context():
        post = db.session.get(Post, post_id)
        assert post.slug == 'lenovo-e430c'
        assert post.seo_title == 'BIOS Lenovo personalizada'
        assert post.seo_description == 'Descrição personalizada'
    assert client.post(f'/admin/posts/{post_id}/update', data=data).get_json()['success']
    body = client.get('/bios/lenovo-e430c').get_data(as_text=True)
    assert html.unescape(body.split('<title>', 1)[1].split('</title>', 1)[0]) == meta['title']
    assert html.unescape(body.split('<meta name="description" content="', 1)[1].split('"', 1)[0]) == meta['description']
    data['category_id'] = other_id
    assert client.post(f'/admin/posts/{post_id}/update', data=data).get_json()['success']
    redirect = client.get('/bios/lenovo-e430c')
    assert redirect.status_code == 301
    assert redirect.headers['Location'].endswith('/firmware/lenovo-e430c')
    client.get('/logout')
    with client.session_transaction() as session:
        session.clear()
    assert client.post('/admin/posts/seo-preview', data=data).status_code == 302
    assert client.get('/admin/posts/seo-audit').status_code == 302


def test_custom_slug_is_used_on_create(client):
    admin_id = create_user(username='seo-slug-admin', role='admin')
    login(client, admin_id)
    with app.app_context():
        category = Category(name='BIOS', slug='bios', is_active=True, is_visible=True)
        db.session.add(category)
        db.session.commit()
        category_id = category.id
    data = {'category': category_id, 'title': 'BIOS equipamento teste',
            'content': '<p>Informações técnicas do equipamento.</p>',
            'download_link': 'https://example.test/bios.bin', 'slug': 'BIOS Personalizada',
            'status': 'published'}
    response = client.post('/admin/posts/create', data=data, headers={'X-Requested-With': 'XMLHttpRequest'})
    assert response.status_code < 400
    with app.app_context():
        post = Post.query.filter_by(title=data['title']).one()
        assert post.slug == 'bios-personalizada'
        assert post.seo_title is None and post.seo_description is None
    assert client.get('/bios/bios-personalizada').status_code == 200


def test_live_catalog_version_includes_downloads_metadata_and_category(client):
    with app.app_context():
        category = Category(name='BIOS', slug='bios', is_active=True, is_visible=True)
        db.session.add(category)
        db.session.flush()
        post = Post(title='Live BIOS', content='Arquivo técnico', download_link='https://example.test/bios.bin',
                    slug='live-bios', category_id=category.id, category_str='BIOS', is_active=True)
        db.session.add(post)
        db.session.commit()
        post_id, category_id = post.id, category.id
    def version():
        response = client.get('/api/public-content-version')
        assert response.status_code == 200
        return response.get_json()['version']
    before = version()
    assert client.get('/bios/live-bios', headers={'X-Catalogue-Refresh': '1'}).status_code == 200
    assert version() == before
    with app.app_context():
        post = db.session.get(Post, post_id)
        assert not post.views
        post.downloads = 1
        db.session.commit()
    after = version()
    assert after != before
    with app.app_context():
        post = db.session.get(Post, post_id)
        post.set_metadata('download_files', [
            {'type': 'BIOS', 'url': 'https://example.test/bios.bin', 'format':'BIN'},
            {'type': 'BIOS/EC', 'url': 'https://example.test/ec.rom', 'format':'ROM'},
        ])
        db.session.commit()
    assert version() != after
    import re
    body = client.get('/bios/live-bios').get_data(as_text=True)
    buttons = re.findall(r'<a[^>]*class="btn-download-primary download-btn"[^>]*>(.*?)</a>', body, re.S)
    assert any('<span class="download-button-format">BIN</span>' in button for button in buttons)
    assert any('<span class="download-button-format">ROM</span>' in button for button in buttons)
    assert '<small>BIN</small>' not in body and '<small>ROM</small>' not in body
    before = version()
    with app.app_context():
        db.session.get(Category, category_id).is_active = False
        db.session.commit()
    assert version() != before


def test_menu_hides_subcategories_without_active_posts(client):
    from app import Subcategory

    with app.app_context():
        category = Category(name="BIOS", slug="bios", is_active=True, is_visible=True, show_in_menu=True)
        db.session.add(category)
        db.session.flush()
        filled = Subcategory(category_id=category.id, name="BIOS Notebook", slug="bios-notebook", is_active=True, is_visible=True)
        empty = Subcategory(category_id=category.id, name="BIOS Servidor", slug="bios-servidor", is_active=True, is_visible=True)
        inactive_only = Subcategory(category_id=category.id, name="BIOS Antigas", slug="bios-antigas", is_active=True, is_visible=True)
        legacy = Subcategory(category_id=category.id, name="BIOS Desktop", slug="bios-desktop", is_active=True, is_visible=True)
        db.session.add_all([filled, empty, inactive_only, legacy])
        db.session.flush()
        common = dict(content="Conteúdo técnico.", download_link="https://example.test/bios.bin",
                      category_rel=category, category_str=category.name)
        db.session.add_all([
            Post(title="Acer Aspire E1-510", slug="acer-aspire-e1-510", subcategory_id=filled.id, is_active=True, **common),
            Post(title="Placa antiga", slug="placa-antiga", subcategory_id=inactive_only.id, is_active=False, **common),
            Post(title="Desktop legado", slug="desktop-legado", subcategory="bios-desktop", is_active=True, **common),
        ])
        db.session.commit()

    body = client.get("/").get_data(as_text=True)
    assert "/subcategoria/bios-notebook" in body
    assert "/subcategoria/bios-desktop" in body  # post antigo ligado só pelo slug
    assert "/subcategoria/bios-servidor" not in body
    assert "/subcategoria/bios-antigas" not in body  # só tem post inativo


def test_indexnow_script_visits_do_not_count_as_views(client):
    with app.app_context():
        category = Category(name="BIOS", slug="bios", is_active=True, is_visible=True)
        db.session.add(category)
        db.session.flush()
        post = Post(title="Acer Aspire E1-510", slug="acer-aspire-e1-510", content="Conteúdo técnico.",
                    download_link="https://example.test/bios.bin", category_rel=category,
                    category_str=category.name, is_active=True, views=0)
        db.session.add(post)
        db.session.commit()
        post_id = post.id
        with app.test_request_context():
            path = app_module._post_public_path(post)

    assert client.get(path, headers={"User-Agent": "SiteOwner-IndexNow/1.0"}).status_code == 200
    with app.app_context():
        assert db.session.get(Post, post_id).views == 0
    assert client.get(path, headers={"User-Agent": "Mozilla/5.0"}).status_code == 200
    with app.app_context():
        assert db.session.get(Post, post_id).views == 1


def test_card_text_keeps_spaces_between_html_blocks(client):
    from app import Category, Post, app, db, html_to_card_text

    assert html_to_card_text('<div>🧩 Informações</div><div>RT8206 — Controlador</div>') == '🧩 Informações RT8206 — Controlador'
    assert html_to_card_text('Linha 1<br>Linha 2<p>Fim</p><strong>RT</strong>8206 &amp; co') == 'Linha 1 Linha 2 Fim RT8206 & co'
    with app.app_context():
        category = Category(name='Datasheet', slug='datasheet', is_active=True, is_visible=True)
        db.session.add(category)
        db.session.flush()
        db.session.add(Post(
            title='RT8206 Datasheet - Richtek',
            content='<div>🧩 Informações</div><div>RT8206 — Controlador duplo</div>',
            download_link='https://www.alldatasheet.com/view/RT8206.html',
            category_rel=category,
            category_str='Datasheet',
            slug='rt8206-datasheet-richtek',
            is_active=True,
        ))
        db.session.commit()

    for path in ('/', '/categoria/datasheet', '/posts'):
        body = client.get(path).get_data(as_text=True)
        assert 'Informações RT8206' in body, path
        assert 'InformaçõesRT8206' not in body, path
    payload = client.get('/api/category-posts/Datasheet?page=1').get_json()
    assert payload['posts']
    assert payload['posts'][0]['card_descriptions']['home'].startswith('🧩 Informações RT8206')
