<script setup>
import { ref, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import { ElIcon } from 'element-plus';
import { View, Menu, Close } from '@element-plus/icons-vue';

const router = useRouter();
const isScrolled = ref(false);
const isMobileMenuOpen = ref(false);

const handleScroll = () => {
  isScrolled.value = window.scrollY > 20;
};

const goLogin = () => {
  isMobileMenuOpen.value = false;
  router.push('/login');
};

const goRegister = () => {
  isMobileMenuOpen.value = false;
  router.push('/register');
};

const toggleMobileMenu = () => {
  isMobileMenuOpen.value = !isMobileMenuOpen.value;
};

onMounted(() => {
  window.addEventListener('scroll', handleScroll);
});
</script>

<template>
  <div class="landing-layout">
    <header class="landing-header" :class="{ scrolled: isScrolled }">
      <div class="landing-header-inner">
        <div class="landing-logo" @click="router.push('/')">
          <div class="landing-logo-icon">
            <ElIcon :size="20" color="#ffffff">
              <View />
            </ElIcon>
          </div>
          <span class="landing-logo-text">小星评审</span>
        </div>
        
        <nav class="landing-nav">
          <a href="#features" class="landing-nav-item">功能特性</a>
          <a href="#how-it-works" class="landing-nav-item">使用流程</a>
          <a href="#pricing" class="landing-nav-item">价格方案</a>
          <a href="#about" class="landing-nav-item">关于我们</a>
        </nav>
        
        <div class="landing-actions">
          <button class="btn-login" @click="goLogin">登录</button>
          <button class="btn-register" @click="goRegister">免费试用</button>
        </div>
        
        <button class="mobile-menu-btn" @click="toggleMobileMenu">
          <ElIcon :size="24" v-if="!isMobileMenuOpen"><Menu /></ElIcon>
          <ElIcon :size="24" v-else><Close /></ElIcon>
        </button>
      </div>
    </header>
    
    <div class="mobile-menu-overlay" v-if="isMobileMenuOpen" @click="toggleMobileMenu"></div>
    <div class="landing-mobile-menu" :class="{ open: isMobileMenuOpen }">
      <nav class="mobile-nav">
        <a href="#features" class="mobile-nav-item" @click="toggleMobileMenu">功能特性</a>
        <a href="#how-it-works" class="mobile-nav-item" @click="toggleMobileMenu">使用流程</a>
        <a href="#pricing" class="mobile-nav-item" @click="toggleMobileMenu">价格方案</a>
        <a href="#about" class="mobile-nav-item" @click="toggleMobileMenu">关于我们</a>
      </nav>
      <div class="mobile-actions">
        <button class="btn-login" @click="goLogin">登录</button>
        <button class="btn-register" @click="goRegister">免费试用</button>
      </div>
    </div>
    
    <main class="landing-main">
      <router-view />
    </main>
    
    <footer class="landing-footer">
      <div class="footer-inner">
        <div class="footer-section">
          <div class="footer-logo">
            <div class="landing-logo-icon">
              <ElIcon :size="16" color="#ffffff">
                <View />
              </ElIcon>
            </div>
            <span class="footer-logo-text">小星评审</span>
          </div>
          <p class="footer-desc">AI驱动的智能论文评分系统，让教学评估更高效、更公平</p>
        </div>
        
        <div class="footer-links">
          <div class="footer-link-group">
            <h4>产品</h4>
            <a href="#features">功能特性</a>
            <a href="#pricing">价格方案</a>
            <a href="#how-it-works">使用流程</a>
          </div>
          <div class="footer-link-group">
            <h4>资源</h4>
            <a href="#">帮助中心</a>
            <a href="#">API文档</a>
            <a href="#">开发者社区</a>
          </div>
          <div class="footer-link-group">
            <h4>公司</h4>
            <a href="#about">关于我们</a>
            <a href="#">联系我们</a>
            <a href="#">隐私政策</a>
          </div>
        </div>
        
        <div class="footer-bottom">
          <p>2026 小星评审. 保留所有权利.</p>
        </div>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.landing-layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.landing-header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 1000;
  padding: 16px 24px;
  background: transparent;
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
}

.landing-header.scrolled {
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(20px);
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.06);
}

.landing-header-inner {
  max-width: 1400px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.landing-logo {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}

.landing-logo-icon {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 4px 12px rgba(99, 102, 241, 0.3);
}

.landing-logo-text {
  font-size: 18px;
  font-weight: 700;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.landing-header.scrolled .landing-logo-text {
  background: linear-gradient(135deg, #1e293b, #334155);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.landing-nav {
  display: flex;
  align-items: center;
  gap: 32px;
}

.landing-nav-item {
  font-size: 14px;
  font-weight: 600;
  color: rgba(255, 255, 255, 1);
  text-decoration: none;
  transition: all 0.3s ease;
  position: relative;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
}

.landing-header.scrolled .landing-nav-item {
  color: #1e293b;
}

.landing-nav-item:hover {
  color: #6366f1;
}

.landing-nav-item::after {
  content: '';
  position: absolute;
  bottom: -4px;
  left: 0;
  width: 0;
  height: 2px;
  background: linear-gradient(90deg, #6366f1, #8b5cf6);
  border-radius: 2px;
  transition: width 0.3s ease;
}

.landing-nav-item:hover::after {
  width: 100%;
}

.landing-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.btn-login {
  padding: 8px 20px;
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.8);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s ease;
  background: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 1);
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.2);
}

.landing-header.scrolled .btn-login {
  color: #1e293b;
}

.btn-login:hover {
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
}

.btn-register {
  padding: 8px 24px;
  border-radius: 12px;
  border: none;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s ease;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: white;
  box-shadow: 0 4px 16px rgba(99, 102, 241, 0.35);
}

.btn-register:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(99, 102, 241, 0.45);
}

.btn-register:active {
  transform: translateY(0);
}

.mobile-menu-btn {
  display: none;
  width: 36px;
  height: 36px;
  border: none;
  background: transparent;
  cursor: pointer;
  color: white;
}

.landing-header.scrolled .mobile-menu-btn {
  color: #1e293b;
}

.landing-main {
  flex: 1;
}

.landing-mobile-menu {
  position: fixed;
  top: 72px;
  left: 24px;
  right: 24px;
  background: rgba(255, 255, 255, 0.98);
  backdrop-filter: blur(20px);
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 12px 48px rgba(0, 0, 0, 0.1);
  opacity: 0;
  transform: translateY(-20px);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  z-index: 1001;
  pointer-events: none;
}

.landing-mobile-menu.open {
  opacity: 1;
  transform: translateY(0);
  pointer-events: auto;
}

.mobile-menu-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.3);
  z-index: 1000;
}

.mobile-nav {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.mobile-nav-item {
  padding: 12px 16px;
  border-radius: 10px;
  font-size: 15px;
  font-weight: 500;
  color: #475569;
  text-decoration: none;
  transition: all 0.2s ease;
}

.mobile-nav-item:hover {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
}

.mobile-actions {
  display: flex;
  gap: 12px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
}

.mobile-actions .btn-login,
.mobile-actions .btn-register {
  flex: 1;
  padding: 10px;
}

.landing-footer {
  background: linear-gradient(135deg, #1e293b, #0f172a);
  padding: 48px 24px 24px;
}

.footer-inner {
  max-width: 1400px;
  margin: 0 auto;
}

.footer-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 32px;
}

.footer-logo {
  display: flex;
  align-items: center;
  gap: 10px;
}

.footer-logo-text {
  font-size: 18px;
  font-weight: 700;
  color: white;
}

.footer-desc {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.6);
  max-width: 300px;
}

.footer-links {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 24px;
  margin-bottom: 32px;
}

.footer-link-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.footer-link-group h4 {
  font-size: 14px;
  font-weight: 600;
  color: white;
  margin: 0;
}

.footer-link-group a {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.6);
  text-decoration: none;
  transition: color 0.2s ease;
}

.footer-link-group a:hover {
  color: #a5b4fc;
}

.footer-bottom {
  padding-top: 16px;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
}

.footer-bottom p {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.4);
  text-align: center;
  margin: 0;
}

@media (max-width: 768px) {
  .landing-nav {
    display: none;
  }
  
  .landing-actions {
    display: none;
  }
  
  .mobile-menu-btn {
    display: flex;
    align-items: center;
    justify-content: center;
  }
  
  .footer-links {
    grid-template-columns: 1fr;
  }
  
  .footer-section {
    margin-bottom: 24px;
  }
}
</style>