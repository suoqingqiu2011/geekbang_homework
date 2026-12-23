/**
 * Vitest 全局初始化与桩（jsdom 环境）。
 * 依据：design/05-frontend-design.md §1.2、_technical-decisions.md TD-10。
 */

// jsdom 未实现 matchMedia：提供最小桩，供窄屏判断相关组件使用
if (typeof window !== 'undefined' && typeof window.matchMedia !== 'function') {
  window.matchMedia = (query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  })
}

// jsdom 未实现 scrollIntoView：提供空实现，避免滚动定位调用抛错
if (typeof Element !== 'undefined' && typeof Element.prototype.scrollIntoView !== 'function') {
  Element.prototype.scrollIntoView = () => {}
}
