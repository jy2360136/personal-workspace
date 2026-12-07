import { mkdir, writeFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import path from 'node:path'

const requireFromFrontend = createRequire(path.resolve(process.cwd(), 'package.json'))
const { chromium } = requireFromFrontend('playwright')

const baseUrl = process.env.PERSONAL_AI_OS_WEB_URL || 'http://127.0.0.1:5173'
const outputDir = process.env.UI_SCREENSHOT_DIR || path.resolve(process.cwd(), '..', 'test-results', '2026-12-05-ui-round')
await mkdir(outputDir, { recursive: true })

const browser = await chromium.launch({ channel: 'chrome', headless: true })
const desktop = await browser.newPage({ viewport: { width: 1176, height: 966 } })
const report = {}

try {
  await desktop.goto(`${baseUrl}/login`, { waitUntil: 'networkidle' })
  if (await desktop.getByRole('button', { name: '登录' }).count()) {
    await desktop.getByLabel('用户名').fill('admin')
    await desktop.getByLabel('密码').fill('admin')
    await desktop.getByRole('button', { name: '登录' }).click()
    await desktop.waitForURL('**/inbox')
  }

  await desktop.getByRole('button', { name: /待处理/ }).first().waitFor()
  const inboxSearch = desktop.getByPlaceholder('搜索来源...')
  const inboxSearchBox = await inboxSearch.boundingBox()
  const inboxIconBox = await inboxSearch.locator('xpath=..').locator('svg').boundingBox()
  const inboxDoc = await desktop.evaluate(() => ({
    innerWidth: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }))
  const sourceTabs = await desktop.getByTestId('source-filter-tabs').evaluate((el) => ({
    clientWidth: el.clientWidth,
    scrollWidth: el.scrollWidth,
  }))
  const pendingTab = await desktop.getByRole('button', { name: /待处理 \d+/ }).first().evaluate((el) => ({
    text: el.textContent?.trim(),
    clientWidth: el.clientWidth,
    scrollWidth: el.scrollWidth,
  }))
  const externalLink = desktop.locator('a[title="打开原文"]').first()
  report.inbox = {
    document: inboxDoc,
    sourceTabs,
    pendingTab,
    searchIconCentered: Boolean(
      inboxSearchBox && inboxIconBox &&
      Math.abs((inboxSearchBox.y + inboxSearchBox.height / 2) - (inboxIconBox.y + inboxIconBox.height / 2)) <= 1.5
    ),
    externalLink: {
      count: await externalLink.count(),
      href: (await externalLink.count()) ? await externalLink.getAttribute('href') : null,
      target: (await externalLink.count()) ? await externalLink.getAttribute('target') : null,
    },
  }
  await desktop.screenshot({ path: path.join(outputDir, 'inbox-desktop.png'), fullPage: true })

  await desktop.goto(`${baseUrl}/topics`, { waitUntil: 'networkidle' })
  const topicSearch = desktop.getByPlaceholder('搜索主题...')
  await topicSearch.waitFor()
  const topicSearchBox = await topicSearch.boundingBox()
  const topicIconBox = await topicSearch.locator('xpath=..').locator('svg').boundingBox()
  const topicDoc = await desktop.evaluate(() => ({
    innerWidth: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }))
  const startResearch = desktop.getByRole('button', { name: '开始研究' }).first()
  const startResearchBox = await startResearch.boundingBox()
  const startResearchMetrics = await startResearch.evaluate((el) => ({
    text: el.textContent?.trim(),
    clientWidth: el.clientWidth,
    scrollWidth: el.scrollWidth,
  }))
  report.topics = {
    document: topicDoc,
    searchIconCentered: Boolean(
      topicSearchBox && topicIconBox &&
      Math.abs((topicSearchBox.y + topicSearchBox.height / 2) - (topicIconBox.y + topicIconBox.height / 2)) <= 1.5
    ),
    overviewTabCount: await desktop.getByRole('button', { name: '概览' }).count(),
    metricCardCount: await desktop.locator('main .grid.grid-cols-2').count(),
    startResearch: {
      ...startResearchMetrics,
      boundingBox: startResearchBox,
      insideViewport: Boolean(startResearchBox && startResearchBox.x >= 0 && startResearchBox.x + startResearchBox.width <= 1176),
    },
  }
  await desktop.screenshot({ path: path.join(outputDir, 'topics-desktop.png'), fullPage: true })

  const mobile = await browser.newPage({ viewport: { width: 360, height: 800 } })
  await mobile.goto(`${baseUrl}/login`, { waitUntil: 'networkidle' })
  if (await mobile.getByRole('button', { name: '登录' }).count()) {
    await mobile.getByLabel('用户名').fill('admin')
    await mobile.getByLabel('密码').fill('admin')
    await mobile.getByRole('button', { name: '登录' }).click()
    await mobile.waitForURL('**/inbox')
  }
  await mobile.getByRole('button', { name: /待处理/ }).first().waitFor()
  report.mobile = await mobile.evaluate(() => ({
    innerWidth: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }))
  const mobileSourceTabs = await mobile.getByTestId('source-filter-tabs').evaluate((el) => ({
    clientWidth: el.clientWidth,
    scrollWidth: el.scrollWidth,
  }))
  report.mobile.sourceTabs = mobileSourceTabs
  await mobile.screenshot({ path: path.join(outputDir, 'inbox-mobile.png'), fullPage: true })
  await mobile.close()

  await writeFile(path.join(outputDir, 'playwright-metrics.json'), JSON.stringify(report, null, 2), 'utf8')
  console.log(JSON.stringify(report, null, 2))

  if (!report.inbox.searchIconCentered || !report.topics.searchIconCentered) {
    throw new Error('Search icon is not vertically centered')
  }
  if (report.inbox.document.scrollWidth > report.inbox.document.innerWidth) {
    throw new Error('Desktop inbox has horizontal overflow')
  }
  if (report.topics.document.scrollWidth > report.topics.document.innerWidth) {
    throw new Error('Desktop topics has horizontal overflow')
  }
  if (report.mobile.scrollWidth > report.mobile.innerWidth) {
    throw new Error('Mobile inbox has horizontal overflow')
  }
  if (report.topics.overviewTabCount !== 0 || report.topics.metricCardCount !== 0) {
    throw new Error('Topics page still has removed overview UI')
  }
  if (!report.topics.startResearch.insideViewport || report.topics.startResearch.scrollWidth > report.topics.startResearch.clientWidth) {
    throw new Error('Topics page start research button is clipped')
  }
} finally {
  await browser.close()
}
