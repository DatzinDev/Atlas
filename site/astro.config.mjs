// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

const repo = 'https://github.com/DatzinDev/Atlas';

export default defineConfig({
	site: 'https://amatl.datzin.com.mx',
	integrations: [
		starlight({
			title: 'Amatl',
			description: 'Publish PostGIS as GeoJSON, vector tiles and downloads, with access control per dataset.',
			logo: { src: './src/assets/logo.svg' },
			favicon: '/favicon.svg',
			head: [
				{ tag: 'meta', attrs: { property: 'og:image', content: 'https://amatl.datzin.com.mx/og.png' } },
				{ tag: 'meta', attrs: { property: 'og:image:width', content: '1200' } },
				{ tag: 'meta', attrs: { property: 'og:image:height', content: '630' } },
				{ tag: 'meta', attrs: { property: 'og:image:alt', content: 'Amatl: publish PostGIS on the web' } },
			],
			customCss: ['@fontsource/outfit/600.css', './src/styles/theme.css'],
			social: [{ icon: 'github', label: 'GitHub', href: repo }],
			editLink: { baseUrl: `${repo}/edit/develop/site/` },
			lastUpdated: true,
			sidebar: [
				{ label: 'Start here', items: ['start/quick-start', 'start/installation', 'start/concepts'] },
				{ label: 'Configuration', items: ['configuration/reference', 'configuration/datasets', 'configuration/authentication'] },
				{ label: 'Guides', items: ['guides/maplibre', 'guides/deployment', 'guides/migrating-from-geoserver'] },
				{ label: 'Reference', items: ['reference/api', 'reference/operations', 'reference/benchmarks'] },
				{ label: 'Project', items: [
					{ label: 'Contributing', link: `${repo}/blob/develop/CONTRIBUTING.md` },
					{ label: 'Changelog', link: `${repo}/blob/develop/CHANGELOG.md` },
				] },
			],
		}),
	],
});
