import unittest
from unittest.mock import patch
from deploy.preparar_sitio_publico import latest_home_publications,home_publications_hero,home_budget_feature,restructure_home,load_json
class HomeEditorialTests(unittest.TestCase):
    def test_current_selection(self):
        items=latest_home_publications()
        self.assertEqual(len(items),3)
        from pathlib import Path
        from scripts.generar_newsletter_feed import editions
        published = editions(Path(__file__).parent / 'deploy/site-overlay')
        self.assertEqual(items[1]['url'], published[-1]['url'])
        self.assertIn('informe-coyuntura-02',items[2]['url'])
    def test_new_report_replaces_previous(self):
        def changed(name):
            data=load_json(name)
            if name=='deploy/reports-registry.json':
                previous = max((r for r in data['reports'] if 'informe-coyuntura-' in r['url']),
                               key=lambda r: r['period'])
                from datetime import date, timedelta
                next_period = (date.fromisoformat(previous['period']) + timedelta(days=1)).isoformat()
                data['reports'].append(dict(previous,period=next_period,title='Nueva edición'))
            return data
        with patch('deploy.preparar_sitio_publico.load_json',side_effect=changed):
            self.assertEqual(latest_home_publications()[2]['title'],'Nueva edición')
    def test_static_accessible_links(self):
        hero=home_publications_hero()
        self.assertEqual(hero.count('<article'),3)
        self.assertEqual(hero.count('<h1>'),1)
        self.assertIn('tabindex="0"',hero)
        self.assertNotIn('setInterval',hero)

    def test_budget_feature_and_health_link(self):
        self.assertEqual(latest_home_publications()[0]['url'],'/presupuesto/2027/')
        hero=home_budget_feature()
        self.assertIn('href="/publicaciones/informes/salud-mental-caba/"',hero)
        self.assertIn('Leer el informe de salud mental',hero)
    def test_disabled_feature_restores_automatic_selection(self):
        def changed(name):
            data=load_json(name)
            if name.endswith('home-editorial.json'):
                data['budget_feature']['enabled']=False
            return data
        with patch('deploy.preparar_sitio_publico.load_json',side_effect=changed):
            self.assertEqual(home_budget_feature(),'')
    def test_unregistered_feature_is_rejected(self):
        def changed(name):
            data=load_json(name)
            if name.endswith('home-editorial.json'):
                data['budget_feature']['url']='/borrador/'
            return data
        with patch('deploy.preparar_sitio_publico.load_json',side_effect=changed):
            with self.assertRaises(ValueError): latest_home_publications()
    def test_budget_below_cards_and_idempotent(self):
        source='<header class="home-hero"></header><main></main>'
        once=restructure_home(source)
        self.assertLess(once.index('home-publications-track'),once.index('home-budget-feature'))
        twice=restructure_home(once)
        self.assertEqual(twice.count('class="home-budget-feature"'),1)

class BulletinCatalogTests(unittest.TestCase):
    def test_next_edition_updates_both_pages_and_is_idempotent(self):
        import tempfile, shutil
        from pathlib import Path
        from scripts.generar_catalogo_boletines import catalog, generate, validate
        source=Path(__file__).parent/'deploy/site-overlay'
        with tempfile.TemporaryDirectory() as directory:
            site=Path(directory)
            shutil.copytree(source/'publicaciones',site/'publicaciones')
            current=catalog(site)[0]
            latest=site/current['url'].lstrip('/')/'index.html'
            next_edition=current['edition'] + 1
            future=latest.parent.parent/f'boletin-{next_edition:02d}-diciembre-2099'/'index.html'
            future.parent.mkdir()
            future.write_text(latest.read_text().replace(latest.parent.name,future.parent.name).replace(current['period'],'Diciembre 2099'))
            items=generate(site)
            self.assertEqual(items[0]['edition'],next_edition)
            self.assertEqual(items[0]['url'],f'/publicaciones/boletines/{future.parent.name}/')
            snapshots={str(p):p.read_bytes() for p in (site/'publicaciones/index.html',site/'publicaciones/boletines/index.html')}
            generate(site)
            self.assertEqual(snapshots,{p:Path(p).read_bytes() for p in snapshots})
            validate(site)
            broken=site/'publicaciones/index.html'
            broken.write_text(broken.read_text().replace(future.parent.name,latest.parent.name))
            with self.assertRaises(ValueError):validate(site)
