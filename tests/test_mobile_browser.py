"""Browser smoke tests using Flask's isolated database and local asset responses."""
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import sync_playwright, expect
from app import app, db, Category, Post, User, Subcategory, Comment

ORIGIN = 'https://mundodainformatica.com'

@pytest.fixture
def browser_page(client):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True)
        page = context.new_page()
        def serve(route):
            u = urlsplit(route.request.url)
            if u.netloc != 'mundodainformatica.com':
                route.abort()
                return
            if route.request.method != 'GET':
                route.fulfill(status=403, body='Smoke test: no write operations')
                return
            response = client.get(u.path + ('?' + u.query if u.query else ''), base_url=ORIGIN)
            headers = {k:v for k,v in response.headers.items() if k.lower() not in ('content-length','content-encoding','set-cookie')}
            route.fulfill(status=response.status_code, headers=headers, body=response.data)
        page.route('**/*', serve)
        yield page
        browser.close()

@pytest.fixture
def catalog():
    with app.app_context():
        category = Category(name='BIOS', slug='bios', is_active=True, is_visible=True, show_in_menu=True)
        other = Category(name='Esquemas', slug='esquemas', is_active=True, is_visible=True, show_in_menu=True)
        db.session.add_all([category, other])
        db.session.flush()
        sub = Subcategory(name='Notebook', slug='notebook', category_id=category.id)
        db.session.add(sub)
        db.session.add(Post(title='Esquema de teste', content='Arquivo técnico.', download_link='https://example.test/esquema.bin', category_rel=other, category_str='Esquemas', slug='esquema-teste', is_active=True))
        db.session.add(Post(title='BIOS Lenovo LA-K091P', content='Arquivo técnico para consulta.', download_link='https://example.test/bios.bin', category_rel=category, subcategory_rel=sub, category_str='BIOS', slug='bios-lenovo-la-k091p', is_active=True))
        db.session.commit()

def ready(page, path):
    response = page.goto(ORIGIN+path, wait_until='domcontentloaded')
    assert response and response.status == 200, path
    page.wait_for_function("() => window.__mdiMobileReady === true")
    page.wait_for_timeout(350)

def no_overflow(page, path):
    widths = page.evaluate("({viewport:document.documentElement.clientWidth,content:document.documentElement.scrollWidth})")
    assert widths['content'] <= widths['viewport'] + 2, (path, widths)

@pytest.mark.parametrize('width', [320,390,768])
def test_mobile_public_layout(browser_page,catalog,width):
    page=browser_page
    page.set_viewport_size({'width':width,'height':844})
    for path in ['/','/categorias','/categoria/bios','/bios/bios-lenovo-la-k091p','/pesquisa?q=bios','/login','/register','/planos','/faq','/contato','/datasheets']:
        ready(page,path)
        no_overflow(page,path)

def test_navigation_touch(browser_page,catalog):
    page=browser_page
    ready(page,'/')
    menu=page.locator('.mobile-menu-toggle')
    menu.click()
    assert menu.get_attribute('aria-expanded') == 'true'
    group=page.locator('[data-nav-group="categories"]')
    group.click()
    assert group.get_attribute('aria-expanded') == 'true'
    assert page.locator('#primary-navigation .dropdown.active > .dropdown-menu').is_visible()
    expand=page.locator('#primary-navigation .mdi-submenu-toggle').first
    assert expand.is_visible()
    expand.click()
    assert expand.get_attribute('aria-expanded') == 'true'
    assert page.locator('#primary-navigation .dropdown-submenu.active > .submenu-content').is_visible()
    expand.click()
    assert expand.get_attribute('aria-expanded') == 'false'
    plain=page.locator('#primary-navigation .dropdown-item-main').filter(has_text='Esquemas')
    assert plain.count() == 1
    plain.click()
    page.wait_for_url("**/categoria/esquemas")
    expect(menu).to_have_attribute('aria-expanded','false')
    assert not page.evaluate("document.documentElement.classList.contains('mdi-nav-open')")
    page.set_viewport_size({'width':1024,'height':768})
    menu.click()
    group.click()
    assert group.get_attribute('aria-expanded') == 'true'
    page.keyboard.press('Escape')
    assert menu.get_attribute('aria-expanded') == 'false'

def test_reopened_mobile_menu_survives_delayed_navigation(browser_page,catalog):
    page = browser_page
    ready(page, '/')
    # Pause the real async route update after the URL changes, reproducing
    # the timing race independently of network or runner speed.
    page.evaluate("""() => {
        const loader = window.dynamicLoader;
        const original = loader.loadPageStyles.bind(loader);
        loader.loadPageStyles = async (...args) => {
            await new Promise(resolve => { window.releaseNavUpdate = resolve; });
            return original(...args);
        };
    }""")
    menu = page.locator('.mobile-menu-toggle')
    group = page.locator('[data-nav-group="categories"]')
    menu.click()
    group.click()
    page.locator('#primary-navigation .dropdown-item-main').filter(has_text='Esquemas').click()
    page.wait_for_url('**/categoria/esquemas')
    page.wait_for_function("() => typeof window.releaseNavUpdate === 'function'")
    expect(menu).to_have_attribute('aria-expanded', 'false')
    page.set_viewport_size({'width':1024,'height':768})
    menu.click()
    group.click()
    expect(group).to_have_attribute('aria-expanded', 'true')
    page.evaluate("window.releaseNavUpdate()")
    page.wait_for_function("() => window.dynamicLoader.isLoading === false")
    expect(menu).to_have_attribute('aria-expanded', 'true')
    expect(group).to_have_attribute('aria-expanded', 'true')
    expect(page.locator('#primary-navigation .dropdown.active > .dropdown-menu')).to_be_visible()
    assert page.evaluate("document.documentElement.classList.contains('mdi-nav-open')")
    page.keyboard.press('Escape')
    expect(menu).to_have_attribute('aria-expanded', 'false')


def test_desktop_mobile_styles_inactive(browser_page,catalog):
    page=browser_page
    page.set_viewport_size({'width':1440,'height':900})
    ready(page,'/')
    assert not page.locator('.mobile-menu-toggle').is_visible()
    assert not page.evaluate("matchMedia('(max-width:1100px)').matches")
    assert page.locator('#primary-navigation').is_visible()
    assert page.locator('#primary-navigation').evaluate("(el) => getComputedStyle(el).position") != 'fixed'
    no_overflow(page,'desktop homepage')

def test_admin_drawer_and_modal_styles(browser_page,client):
    with app.app_context():
        user=User(username='mobile_admin',email='mobile@example.test',password_hash='unused',role='admin',plan='free',is_active=True)
        db.session.add(user)
        db.session.commit()
        uid=user.id
    with client.session_transaction(base_url=ORIGIN) as session:
        session['_user_id']=str(uid)
        session['_fresh']=True
    page=browser_page
    ready(page,'/admin/posts')
    toggle=page.locator('.mdi-mobile-admin-toggle')
    toggle.click()
    assert toggle.get_attribute('aria-expanded') == 'true'
    assert page.locator('#adminSidebar').evaluate("(el)=>el.classList.contains('show') && !el.inert")
    page.keyboard.press('Escape')
    assert toggle.get_attribute('aria-expanded') == 'false'
    assert page.locator('#adminSidebar').evaluate("(el)=>el.inert")
    # Use existing modal DOM without creating a real post or touching payment operations.
    modal=page.locator('#addPostModal')
    if modal.count():
        modal.evaluate("(el)=>{el.classList.add('show');el.style.display='flex'}")
        content=modal.locator('.modal-content').first
        rect=content.bounding_box()
        assert rect and rect['width'] <= 390 and rect['height'] <= 844


def test_scrolled_menu_fills_viewport(browser_page,catalog):
    page=browser_page
    ready(page,'/')
    page.evaluate("window.scrollTo(0, 650)")
    page.wait_for_function("window.scrollY > 100")
    page.wait_for_timeout(400)
    before=page.evaluate("window.scrollY")
    page.locator('.mobile-menu-toggle').tap()
    expect(page.locator('.mobile-menu-toggle')).to_have_attribute('aria-expanded','true')
    page.wait_for_timeout(350)
    bounds=page.evaluate("""() => {
        const header=document.querySelector('body > header').getBoundingClientRect();
        const menu=document.querySelector('#primary-navigation').getBoundingClientRect();
        return {top:menu.top,bottom:menu.bottom,header:header.bottom,height:innerHeight,menuHeight:menu.height};
    }""")
    assert abs(bounds['top']-bounds['header']) <= 3, bounds
    assert bounds['bottom'] >= bounds['height']-3, bounds
    assert bounds['menuHeight'] > 300, bounds
    page.locator('[data-nav-group="categories"]').tap()
    expect(page.locator('[data-nav-group="categories"]')).to_have_attribute('aria-expanded','true')
    page.locator('.mobile-menu-toggle').tap()
    assert abs(page.evaluate("window.scrollY")-before) <= 3

def test_login_password_after_navigation(browser_page,catalog):
    page=browser_page
    ready(page,'/')
    page.locator('.mobile-menu-toggle').tap()
    page.locator('#primary-navigation a[href="/login"]').first.tap()
    page.wait_for_url("**/login")
    expect(page.locator('#loginForm')).to_be_visible()
    field=page.locator('#password')
    eye=page.locator('#loginForm .password-toggle')
    field.fill('test-password-only')
    for _ in range(2):
        eye.tap()
        expect(field).to_have_attribute('type','text')
        expect(eye).to_have_attribute('aria-pressed','true')
        assert field.input_value() == 'test-password-only'
        assert field.evaluate("(el)=>parseFloat(getComputedStyle(el).paddingRight)") >= 56
        eye.tap()
        expect(field).to_have_attribute('type','password')
        expect(eye).to_have_attribute('aria-pressed','false')

def test_plans_styles_ready_before_visible(browser_page,catalog):
    page=browser_page
    ready(page,'/')
    page.evaluate("""() => {
        window.mdiStyleFlashes=[];
        const check=()=>{
            const root=document.querySelector('.main-content-container');
            const hero=document.querySelector('.plans-hero');
            if(hero && root && getComputedStyle(root).visibility !== 'hidden' && Number(getComputedStyle(root).opacity)>0) {
                if(!getComputedStyle(hero).backgroundImage.includes('gradient')) window.mdiStyleFlashes.push('unstyled');
            }
            requestAnimationFrame(check);
        };
        requestAnimationFrame(check);
    }""")
    for _ in range(2):
        page.evaluate("window.dynamicLoader.loadPage(location.origin + '/planos')")
        expect(page.locator('.plans-hero')).to_be_visible()
        assert page.locator('.plans-hero').evaluate("(el)=>getComputedStyle(el).backgroundImage.includes('gradient')")
        assert page.evaluate("window.mdiStyleFlashes.length") == 0
        page.evaluate("window.dynamicLoader.loadPage(location.origin + '/')")
        expect(page.locator('.hero')).to_be_visible()
        assert page.locator('#plans-css').count()==0


def test_auth_navigation_preserves_document_and_eye_position(browser_page,catalog):
    page = browser_page
    ready(page, '/')
    page.evaluate("window.__authNavigationMarker = 'same-document'")
    page.locator('.mobile-menu-toggle').tap()
    page.locator('#primary-navigation a[href="/login"]').first.tap()
    page.wait_for_url('**/login')
    expect(page.locator('#loginForm')).to_have_attribute('data-auth-bound', 'true')
    assert page.evaluate("window.__authNavigationMarker") == 'same-document'
    field = page.locator('#loginForm #password')
    eye = page.locator('#loginForm .password-toggle')
    field.fill('test-password')
    eye.scroll_into_view_if_needed()
    before = eye.bounding_box()
    page.mouse.move(before['x'] + before['width']/2, before['y'] + before['height']/2)
    page.mouse.down()
    page.wait_for_timeout(150)
    pressed = eye.bounding_box()
    assert abs(pressed['y'] - before['y']) < 1
    assert abs(pressed['x'] - before['x']) < 1
    page.mouse.up()
    expect(field).to_have_attribute('type', 'text')
    expect(eye).to_have_attribute('aria-pressed', 'true')
    page.evaluate("window.dynamicLoader.loadPage(location.origin + '/register?plan=premium')")
    expect(page.locator('#registerForm')).to_have_attribute('data-auth-bound', 'true')
    assert page.evaluate("window.__authNavigationMarker") == 'same-document'
    expect(page.locator('#registerForm input[name="selected_plan"]')).to_have_value('premium')
    page.locator('#registerForm #password').fill('Strong-test123')
    assert page.locator('#strengthText').inner_text() != 'Força da senha'
    page.locator('#registerForm .password-toggle[data-target="password"]').tap()
    expect(page.locator('#registerForm #password')).to_have_attribute('type', 'text')
    page.locator('#registerForm #confirm_password').fill('Strong-test123')
    page.locator('#registerForm .password-toggle[data-target="confirm_password"]').tap()
    expect(page.locator('#registerForm #confirm_password')).to_have_attribute('type', 'text')
    page.go_back()
    expect(page.locator('#loginForm')).to_have_attribute('data-auth-bound', 'true')
    assert page.evaluate("window.__authNavigationMarker") == 'same-document'
    page.locator('#loginForm #password').fill('another-test')
    page.locator('#loginForm .password-toggle').tap()
    expect(page.locator('#loginForm #password')).to_have_attribute('type', 'text')


def test_multi_download_modal_scroll_and_favorite_icon(browser_page, catalog):
    page = browser_page
    with app.app_context():
        post = Post.query.filter_by(slug='bios-lenovo-la-k091p').one()
        post.set_metadata('download_files', [
            {'type': 'BIOS/EC ' + str(i), 'url': 'https://example.test/file-' + str(i) + '.bin',
             'format': 'BIN', 'size': '4 MB'} for i in range(20)
        ])
        db.session.commit()
        post_id = post.id
    page.set_viewport_size({'width':320,'height':600})
    ready(page, '/')
    trigger = page.locator('.multi-download-trigger[data-post-id="%s"]' % post_id).first
    expect(trigger).to_be_visible()
    badge = trigger.locator('xpath=ancestor::div[contains(@class,"post-card")]').locator('.download-types-badge')
    expect(badge).to_have_attribute('data-overflow','true')
    assert badge.evaluate("(el)=>el.getBoundingClientRect().top >= el.previousElementSibling.getBoundingClientRect().bottom - 1")
    # Favorite synchronization must not modify other buttons sharing the ID.
    page.evaluate("""(id) => {
        const manager = new window.FavoriteManager();
        manager.broadcastFavoriteChange(id, true);
        manager.broadcastFavoriteChange(id, false);
    }""", post_id)
    expect(trigger.locator('i').first).to_have_class(re.compile(r'\bfas\b.*\bfa-download\b'))
    trigger.click()
    modal = page.locator('#multiDownloadModal')
    expect(modal).to_be_visible()
    bounds = modal.locator('.multi-download-panel').bounding_box()
    assert bounds['y'] >= 0 and bounds['y'] + bounds['height'] <= 601
    options = modal.locator('#multiDownloadOptions')
    first_option = options.locator('a').first
    main = first_option.locator('.download-option-main')
    size = first_option.locator('.download-option-size')
    expect(size).to_have_text('4 MB')
    assert size.bounding_box()['y'] >= main.bounding_box()['y'] + main.bounding_box()['height'] - 1
    assert options.evaluate("(el)=>el.scrollHeight > el.clientHeight")
    options.evaluate("(el)=>el.scrollTop=el.scrollHeight")
    assert options.evaluate("(el)=>el.scrollTop > 0")
    page.keyboard.press('Escape')
    expect(modal).not_to_be_visible()


@pytest.mark.parametrize('width', [320, 1440])
def test_floating_search_suggestions_and_scroll_position(browser_page, catalog, width):
    page = browser_page
    page.set_viewport_size({'width': width, 'height': 800})
    ready(page, '/')
    trigger = page.locator('#floating-search-btn')
    expect(trigger).to_be_visible()
    page.evaluate("window.scrollTo(0, 650)")
    page.wait_for_function("window.scrollY > 300")
    scroll_top = page.locator('.scroll-top')
    expect(scroll_top).to_have_class(re.compile(r'\bactive\b'))
    page.wait_for_timeout(350)
    search_bounds = trigger.bounding_box()
    scroll_bounds = scroll_top.bounding_box()
    assert search_bounds['y'] + search_bounds['height'] <= scroll_bounds['y']
    trigger.click()
    dialog = page.locator('#floating-search-dialog')
    expect(dialog).to_be_visible()
    field = dialog.locator('#floating-search-input')
    expect(field).to_be_focused()
    field.fill('BIOS Lenovo')
    expect(dialog.locator('.suggestion-item').first).to_be_visible()
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    expect(trigger).to_be_focused()
    no_overflow(page, 'floating search')


def test_search_pagination_and_shared_cards(browser_page, catalog, client):
    with app.app_context():
        category = Category.query.filter_by(name='BIOS').one()
        for i in range(35):
            db.session.add(Post(title=f'BIOS LotePesquisa {i:02}', content='Arquivo técnico.', download_link='https://example.test/bios.bin', category_rel=category, category_str='BIOS', slug=f'bios-lotepesquisa-{i}', is_active=True))
        db.session.commit()
    first = client.get('/api/search/suggestions?q=LotePesquisa&page=1').get_json()
    second = client.get('/api/search/suggestions?q=LotePesquisa&page=2').get_json()
    assert len(first['items']) == 30 and first['has_more']
    assert len(second['items']) == 5 and not second['has_more']
    assert len({item['url'] for item in first['items'] + second['items']}) == 35
    page = browser_page
    ready(page, '/')
    page.locator('#floating-search-btn').click()
    dialog = page.locator('#floating-search-dialog')
    dialog.locator('#floating-search-input').fill('LotePesquisa')
    expect(dialog.locator('.suggestion-item')).to_have_count(30)
    dialog.locator('#floating-search-suggestions').evaluate("(el) => { el.scrollTop = el.scrollHeight; }")
    expect(dialog.locator('.suggestion-item')).to_have_count(35)
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    ready(page, '/pesquisa?q=LotePesquisa&filter=posts')
    expect(page.locator('.search-results-section .post-card')).to_have_count(35)
    expect(page.locator('.search-results-section .post-card .download-btn').first).to_be_visible()
    expect(page.locator('.search-results-section .post-card h3 a').first).to_be_visible()
    expect(page.locator('.search-filters-hero .filter-btn.active')).to_have_attribute('aria-current', 'page')


@pytest.mark.parametrize('width', [320, 1440])
def test_search_navigation_styles_and_functions_without_reload(browser_page, catalog, width):
    page = browser_page
    page.set_viewport_size({'width':width,'height':844})
    ready(page, '/')
    page.evaluate("window.__navigationSmokeToken = 'same-document'")
    page.locator('#floating-search-btn').click()
    page.locator('#floating-search-input').fill('BIOS Lenovo')
    page.locator('#floating-search-form button[type=submit]').click()
    page.wait_for_url('**/pesquisa?*')
    page.wait_for_function("() => !window.dynamicLoader.isLoading")
    assert page.evaluate("window.__navigationSmokeToken") == 'same-document'
    expect(page.locator('.search-results-section .post-card').first).to_be_visible()
    assert page.locator('.search-filters-hero .filter-buttons').evaluate("(el) => ['flex','grid'].includes(getComputedStyle(el).display)")
    no_overflow(page, 'dynamic search')
    for path, selector in [('/planos', '.plans-section'), ('/login', '#loginForm'), ('/pesquisa?q=bios', '.search-results-section'), ('/categorias', '.category-showcase-card'), ('/', '#recent-posts-grid')]:
        page.evaluate("(path) => window.dynamicLoader.loadPage(path)", path)
        page.wait_for_function("() => !window.dynamicLoader.isLoading")
        expect(page.locator(selector).first).to_be_visible()
        assert page.evaluate("window.__navigationSmokeToken") == 'same-document'
        no_overflow(page, path)
    page.evaluate("() => window.dynamicLoader.loadPage('/pesquisa?q=bios')")
    expect(page.locator('#search-input-results')).to_be_visible()
    page.locator('#search-input-results').fill('Esquema')
    expect(page.locator('#search-suggestions-results .suggestion-item').first).to_be_visible()
    assert page.evaluate("typeof window.toggleFavorite === 'function'")


def test_admin_comment_confirmation_layout_after_navigation(browser_page, client, catalog):
    with app.app_context():
        admin = User(username='comment_admin', email='comment-admin@example.test', password_hash='unused', role='admin', plan='free', is_active=True)
        db.session.add(admin)
        db.session.flush()
        post = Post.query.first()
        db.session.add(Comment(content='Comentário de teste', author_name='Autor', author_email='autor@example.test', post_id=post.id, status='pending'))
        db.session.commit()
        uid = admin.id
    with client.session_transaction(base_url=ORIGIN) as session:
        session['_user_id'] = str(uid)
        session['_fresh'] = True
    page = browser_page
    ready(page, '/admin/posts')
    page.evaluate("window.__navigationSmokeToken = 'same-document'")
    page.evaluate("() => window.dynamicLoader.loadPage('/admin/comments')")
    expect(page.locator('.comments-page-card .comment-row').first).to_be_visible()
    assert page.evaluate("window.__navigationSmokeToken") == 'same-document'
    for width in [320, 390, 1024, 1440]:
        page.set_viewport_size({'width':width,'height':844})
        row = page.locator('.comments-page-card .comment-row').first
        buttons = row.locator('.action-buttons')
        assert buttons.evaluate("(el) => getComputedStyle(el).flexDirection") == 'column'
        for action, icon in [('approve', 'fa-check-circle'), ('reject', 'fa-ban'), ('delete', 'fa-trash-alt')]:
            row.locator('.btn-' + action).click()
            dialog = page.locator('#commentActionDialog')
            expect(dialog).to_be_visible()
            expect(dialog.locator('#commentActionAccept i')).to_have_class(re.compile(icon))
            assert dialog.locator('.comment-action-footer').evaluate("(el) => getComputedStyle(el).justifyContent") == 'center'
            assert dialog.bounding_box()['width'] <= width
            dialog.locator('.comment-action-footer [data-comment-action-cancel]').click()
            expect(dialog).not_to_be_visible()


@pytest.mark.parametrize('width', [320, 1440])
def test_shared_card_rendering_after_pagination(browser_page, client, catalog, width):
    with app.app_context():
        category = Category.query.filter_by(name='BIOS').one()
        for i in range(12):
            db.session.add(Post(title=f'BIOS Design System {i:02}', content='Arquivo técnico de teste.', board_code=f'DS-{i:02}', download_link='https://example.test/bios.bin', category_rel=category, category_str='BIOS', slug=f'bios-design-system-{i}', is_active=True))
        db.session.commit()
    payload = client.get('/api/recent-posts?page=2').get_json()
    assert payload['success'] and payload['posts']
    assert all('card_descriptions' in post and 'board_code' in post for post in payload['posts'])
    page = browser_page
    page.set_viewport_size({'width':width,'height':844})
    ready(page, '/')
    expect(page.locator('#recent-posts-grid .post-card-actions').first).to_be_visible()
    page.locator('#home-pagination-top .home-page-next').click()
    expect(page.locator('#recent-posts-container')).to_have_attribute('data-current-page','2')
    expect(page.locator('#recent-posts-grid .post-card-actions').first).to_be_visible()
    no_overflow(page, 'home pagination')
    ready(page, '/posts')
    expect(page.locator('#all-posts-grid .post-card-actions').first).to_be_visible()
    initial = page.locator('#all-posts-grid .post-card').count()
    page.locator('#load-more-btn').click()
    page.wait_for_function("(initial) => document.querySelectorAll('#all-posts-grid .post-card').length > initial", arg=initial)
    assert page.locator('#all-posts-grid .post-card:not(:has(.post-card-actions))').count() == 0
    no_overflow(page, 'catalogue pagination')
    ready(page, '/categoria/bios')
    expect(page.locator('#category-posts-grid .post-card-actions').first).to_be_visible()
    no_overflow(page, 'category shared cards')
    ready(page, '/pesquisa?q=Design%20System')
    expect(page.locator('.search-results-section .post-card-actions').first).to_be_visible()
    no_overflow(page, 'search shared cards')


def test_shared_dialog_and_favorite_lifecycle(browser_page, catalog):
    page = browser_page
    ready(page, '/')
    page.evaluate("() => { window.__initialFavoriteManager = window.favoriteManager; window.__initialFavoriteModal = document.getElementById('favorite-confirm-modal'); }")
    page.evaluate("() => window.dynamicLoader.loadPage('/planos')")
    page.wait_for_function("() => !window.dynamicLoader.isLoading")
    expect(page.locator('.plans-section')).to_have_attribute('data-mdi-plans-initialized','true')
    page.evaluate("() => window.dynamicLoader.loadPage('/pesquisa?q=bios')")
    page.wait_for_function("() => !window.dynamicLoader.isLoading")
    assert page.evaluate("window.favoriteManager === window.__initialFavoriteManager && document.getElementById('favorite-confirm-modal') === window.__initialFavoriteModal")
    page.locator('#floating-search-btn').click()
    expect(page.locator('#floating-search-dialog')).to_have_class(re.compile('mdi-dialog'))
    expect(page.locator('#floating-search-dialog')).to_be_visible()
    page.keyboard.press('Escape')
    expect(page.locator('#floating-search-dialog')).not_to_be_visible()


def test_global_admin_confirmation_cancels_destructive_form(browser_page, client, catalog):
    with app.app_context():
        admin = User(username='confirm_admin', email='confirm-admin@example.test', password_hash='unused', role='admin', plan='free', is_active=True)
        db.session.add(admin)
        db.session.commit()
        uid = admin.id
    with client.session_transaction(base_url=ORIGIN) as session:
        session['_user_id'] = str(uid)
        session['_fresh'] = True
    page = browser_page
    ready(page, '/admin/posts')
    page.evaluate("""() => {
        window.__confirmRequests = 0;
        const form = document.createElement('form');
        form.dataset.mdiConfirmMessage = 'Excluir registro de teste?';
        form.dataset.mdiConfirmTitle = 'Excluir registro?';
        form.id = 'mdi-test-form';
        form.innerHTML = '<button type="submit">Excluir registro</button>';
        form.addEventListener('submit', event => {
            // Capture the second, explicitly confirmed submission without sending a request.
            if (form.dataset.testApproved === 'true') {
                event.preventDefault();
                window.__confirmRequests++;
            }
        });
        document.body.appendChild(form);
        form.requestSubmit();
    }""")
    dialog = page.locator('#adminConfirmModal')
    expect(dialog).to_be_visible()
    expect(dialog.locator('[data-mdi-confirm-title]')).to_have_text('Excluir registro?')
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    assert page.evaluate("window.__confirmRequests") == 0
    page.evaluate("() => document.getElementById('mdi-test-form').requestSubmit()")
    expect(dialog).to_be_visible()
    # Remove the synthetic form before accepting, to exercise the detached-form guard.
    page.evaluate("() => document.getElementById('mdi-test-form').remove()")
    dialog.locator('[data-mdi-confirm-accept]').click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate("window.__confirmRequests") == 0


@pytest.mark.parametrize('width', [320, 390, 1440])
def test_pdf_card_pair_and_text_search(browser_page, catalog, width):
    page = browser_page
    page.set_viewport_size({'width':width,'height':844})
    ready(page,'/')
    page.evaluate("""() => {
        const grid=document.getElementById('recent-posts-grid');
        const post={id:987,title:'PDF de teste',post_url:'/post/987',image_url:'/static/images/posts/default.jpg',category_icon:'fas fa-file-alt',category_str:'Datasheet',content:'Teste',download_link:'/download/987',datasheet_pdf:{page:'/download/987?modo=visualizar',src:'/download/987?modo=pdf'},download_files:[]};
        grid.prepend(window.MdiPostCard.build(post,true));
    }""")
    card=page.locator('[data-post-card-id="987"]')
    download=card.locator('.btn-download')
    open_pdf=card.locator('.btn-open-pdf')
    a,b=download.bounding_box(),open_pdf.bounding_box()
    assert a and b and abs(a['y']-b['y']) < 2 and a['x']+a['width'] <= b['x']+1
    assert abs(a['width']-b['width']) < 3
    no_overflow(page,'pdf card pair')
    # Local deterministic PDF.js interface fixture; no external PDF fetch or quota changes.
    page.route('**/test-pdf-fixture',lambda route:route.fulfill(status=200,content_type='application/pdf',body=b'%PDF-1.7'))
    page.evaluate("""() => {
        window.pdfjsLib={
            GlobalWorkerOptions:{},
            getDocument(){return {promise:Promise.resolve({
                numPages:2,
                getPage(number){return Promise.resolve({
                    getViewport({scale}){return {width:600*scale,height:800*scale,convertToViewportPoint:(x,y)=>[x*scale,(800-y)*scale]};},
                    getTextContent(){return Promise.resolve({items:[{str:number===1?'BIOS Lenovo BIOS':'BIOS Acer',width:180,transform:[12,0,0,12,20,740]}]});},
                    render(){return {promise:Promise.resolve(),cancel(){}};}
                });},destroy(){return Promise.resolve();}
            })};}
        };
        window.MdiPdfViewer.open({src:'/test-pdf-fixture',title:'PDF de teste'});
    }""")
    dock=page.locator('.mdi-pdf-dock')
    expect(dock.locator('.mdi-pdf-sheet')).to_have_count(2)
    dock.locator('[data-dock-action="find"]').click()
    field=dock.locator('.mdi-pdf-find-input')
    field.fill('bios')
    expect(dock.locator('.mdi-pdf-find-count')).to_have_text('1 / 3')
    expect(dock.locator('.mdi-pdf-highlight.is-active')).to_be_visible()
    dock.get_by_role('button',name='Próxima ocorrência').click()
    expect(dock.locator('.mdi-pdf-find-count')).to_have_text('2 / 3')
    dock.get_by_role('button',name='Próxima ocorrência').click()
    expect(dock.locator('.mdi-pdf-find-count')).to_have_text('3 / 3')
    assert dock.locator('[data-page="2"] .mdi-pdf-highlight.is-active').count() == 1
    field.fill('nao-existe')
    expect(dock.locator('.mdi-pdf-find-count')).to_have_text('Nenhum resultado')
    no_overflow(page,'pdf search')
    field.press('Escape')
    expect(dock.locator('.mdi-pdf-find')).not_to_be_visible()
    expect(dock).to_be_visible()


def test_background_catalogue_update_preserves_home_grid(browser_page, catalog):
    page=browser_page
    ready(page,'/')
    page.evaluate("""() => {
        window.originalGrid=document.getElementById('recent-posts-grid');
        window.originalCard=window.originalGrid.firstElementChild;
    }""")
    assert page.evaluate("() => window.dynamicLoader.refreshPublicCatalogue(true)")
    assert page.evaluate("window.originalGrid === document.getElementById('recent-posts-grid')")
    assert page.evaluate("window.originalCard === document.getElementById('recent-posts-grid').firstElementChild")
    assert page.evaluate("getComputedStyle(document.querySelector('.main-content-container')).visibility") == 'visible'
