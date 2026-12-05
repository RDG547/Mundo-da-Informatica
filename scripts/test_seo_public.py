"""Regression checks for crawlable public pages, without a production database."""
import ast
import re
import unittest
from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'app.py').read_text(encoding='utf-8')
TEMPLATE = (ROOT / 'templates/base.html').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)

class PublicSeoTests(unittest.TestCase):
    def test_technical_title_keeps_board_and_file_type(self):
        # Render the actual metadata block from the production template.
        start = TEMPLATE.index("{% set site_name =")
        end = TEMPLATE.index("<!-- Meta Tags -->", start)
        env = Environment(autoescape=True)
        post = SimpleNamespace(
            title='Lenovo ThinkPad Edge E430C [LA-8131P / U5 / U6]',
            model='Lenovo ThinkPad Edge E430C', board_code='LA-8131P',
            file_type='BIOS/EC', category_rel=None, category_str='BIOS',
            seo_title=None, seo_description=None, content='<p>Arquivo BIN.</p>',
        )
        request = SimpleNamespace(endpoint='post_by_slug', args={})
        result = env.from_string(TEMPLATE[start:end]).render(
            site_configs={}, post=post, request=request,
        )
        title = re.search(r'<title>(.*?)</title>', result, re.S).group(1)
        self.assertIn('BIOS/EC', title)
        self.assertIn('LA-8131P', title)
        self.assertIn('E430C', title)
        self.assertEqual(title.count('LA-8131P'), 1)
        post.seo_title = 'Arquivo Lenovo'
        result = env.from_string(TEMPLATE[start:end]).render(
            site_configs={}, post=post, request=request,
        )
        title = re.search(r'<title>(.*?)</title>', result, re.S).group(1)
        self.assertIn('LA-8131P', title)
        self.assertIn('E430C', title)

    def test_filtered_datasheets_are_not_indexed(self):
        node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_robots_directive_for_request')
        namespace = {'g': SimpleNamespace(), 'SEO_PRIVATE_ENDPOINT_PREFIXES': ('admin', 'api_'),
                     'SEO_PRIVATE_PATH_PREFIXES': ('/admin', '/api/', '/download/')}
        exec(compile(ast.Module(body=[node], type_ignores=[]), '<seo>', 'exec'), namespace)
        request = SimpleNamespace(endpoint='datasheet_library', path='/datasheets', args={})
        namespace['request'] = request
        self.assertTrue(namespace[node.name]().startswith('index,follow'))
        for key in ('q', 'category', 'manufacturer'):
            request.args = {key: 'test'}
            self.assertEqual(namespace[node.name](), 'noindex,follow')
        request.endpoint, request.path = 'admin_dashboard', '/admin'
        self.assertEqual(namespace[node.name](), 'noindex,nofollow,noarchive')

    def test_public_only_rate_limits(self):
        for name in ('post', 'post_by_slug', 'category', 'subcategory', 'posts', 'datasheet_component_detail'):
            node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)
            decorators = [ast.unparse(d) for d in node.decorator_list]
            self.assertTrue(any('limiter.limit' in d and '180 per hour' in d and 'GET' in d for d in decorators), name)

if __name__ == '__main__':
    unittest.main()
