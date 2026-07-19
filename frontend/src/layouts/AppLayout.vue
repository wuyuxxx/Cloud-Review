<script setup>
import { useRouter, useRoute } from 'vue-router';
import { ref, onMounted, watch, reactive } from 'vue';
import { ElIcon } from 'element-plus';
import { FolderOpened, Document, View, Menu, Close, User, Setting } from '@element-plus/icons-vue';
import { ElMessage } from 'element-plus';

const router = useRouter();
const route = useRoute();
const activeIndex = ref(0);
const isExpanded = ref(true);
const isMobileMenuOpen = ref(false);
const showUserMenu = ref(false);
let collapseTimer = null;

const userInfo = reactive({
  nickname: '',
  email: '',
  credits: 0
});

const menuItems = [
  { path: '/app', name: '首页', icon: FolderOpened },
  { path: '/app/grading', name: '评分', icon: Document },
  { path: '/app/review', name: '审阅', icon: View }
];

const handleNavClick = (index, item) => {
  activeIndex.value = index;
  isMobileMenuOpen.value = false;
  expandNav();
  console.log('Navigating to:', item.path, 'index:', index);
  router.push(item.path).then(() => {
    console.log('Navigation completed to:', router.currentRoute.value.path);
  }).catch(err => {
    console.error('Navigation failed:', err);
  });
};

const expandNav = () => {
  isExpanded.value = true;
  if (collapseTimer) clearTimeout(collapseTimer);
  collapseTimer = setTimeout(() => {
    isExpanded.value = false;
  }, 3000);
};

const toggleMobileMenu = () => {
  isMobileMenuOpen.value = !isMobileMenuOpen.value;
};

const updateActiveIndex = () => {
  const path = route.path;
  if (path === '/app/review' || path.startsWith('/app/review/')) activeIndex.value = 2;
  else if (path === '/app/grading' || path.startsWith('/app/grading/')) activeIndex.value = 1;
  else if (path === '/app') activeIndex.value = 0;
  else activeIndex.value = 0;
};

const loadUserInfo = () => {
  const user = localStorage.getItem('user');
  if (user) {
    const parsed = JSON.parse(user);
    userInfo.nickname = parsed.nickname || parsed.email;
    userInfo.email = parsed.email;
    userInfo.credits = parsed.credits || 0;
  }
};

const goProfile = () => {
  showUserMenu.value = false;
  router.push('/app/profile');
};

const handleLogout = () => {
  localStorage.removeItem('token');
  localStorage.removeItem('user');
  showUserMenu.value = false;
  ElMessage.success('已退出登录');
  router.push('/');
};

onMounted(() => {
  updateActiveIndex();
  loadUserInfo();
  collapseTimer = setTimeout(() => {
    isExpanded.value = false;
  }, 3000);
});

watch(() => route.path, updateActiveIndex);
</script>

<template>
  <div class="app-layout">
    <div class="island-nav" :class="{ collapsed: !isExpanded }" @click.stop>
      <div class="island-inner">
        <div class="island-left" @click.stop="router.push('/app')">
          <div class="logo-icon">
            <ElIcon :size="18" color="#ffffff">
              <View />
            </ElIcon>
          </div>
          <span class="logo-text" v-if="isExpanded">小星评审</span>
        </div>
        
        <div class="island-center">
          <div
            v-for="(item, index) in menuItems"
            :key="item.path"
            class="island-item"
            :class="{ active: index === activeIndex }"
            @click.stop="handleNavClick(index, item)"
          >
            <ElIcon :size="18">
              <component :is="item.icon" />
            </ElIcon>
            <span v-if="isExpanded" class="island-label">{{ item.name }}</span>
            <div v-if="index === activeIndex && !isExpanded" class="active-indicator"></div>
          </div>
        </div>
        
        <div class="island-right">
          <div class="user-menu-trigger" @click.stop="showUserMenu = !showUserMenu">
            <div class="user-avatar">
              <ElIcon :size="16"><User /></ElIcon>
            </div>
            <span class="user-name" v-if="isExpanded">{{ userInfo.nickname }}</span>
            <span class="credits-badge" v-if="isExpanded">{{ userInfo.credits }}</span>
          </div>
          <button class="mobile-menu-btn" @click="toggleMobileMenu">
            <ElIcon :size="20" v-if="!isMobileMenuOpen"><Menu /></ElIcon>
            <ElIcon :size="20" v-else><Close /></ElIcon>
          </button>
        </div>
      </div>
    </div>

    <div class="user-menu-overlay" v-if="showUserMenu" @click="showUserMenu = false"></div>
    <div class="user-menu" :class="{ open: showUserMenu }">
      <div class="user-menu-header">
        <div class="user-menu-avatar">
          <ElIcon :size="24"><User /></ElIcon>
        </div>
        <div class="user-menu-info">
          <span class="user-menu-name">{{ userInfo.nickname }}</span>
          <span class="user-menu-email">{{ userInfo.email }}</span>
        </div>
      </div>
      <div class="user-menu-divider"></div>
      <div class="user-menu-item" @click="goProfile">
          <ElIcon :size="16"><Setting /></ElIcon>
          <span>个人中心</span>
        </div>
      <div class="user-menu-item logout" @click="handleLogout">
        <ElIcon :size="16"><Close /></ElIcon>
        <span>退出登录</span>
      </div>
    </div>

    <div class="mobile-menu-overlay" v-if="isMobileMenuOpen" @click="toggleMobileMenu"></div>
    <div class="mobile-menu" :class="{ open: isMobileMenuOpen }">
      <div
        v-for="(item, index) in menuItems"
        :key="item.path"
        class="mobile-menu-item"
        :class="{ active: index === activeIndex }"
        @click="handleNavClick(index, item)"
      >
        <ElIcon :size="20">
          <component :is="item.icon" />
        </ElIcon>
        <span>{{ item.name }}</span>
      </div>
      <div class="mobile-menu-divider"></div>
      <div class="mobile-menu-item" @click="goProfile">
        <ElIcon :size="20"><User /></ElIcon>
        <span>个人中心</span>
      </div>
      <div class="mobile-menu-item logout" @click="handleLogout">
        <ElIcon :size="20"><Close /></ElIcon>
        <span>退出登录</span>
      </div>
    </div>

    <main class="content">
      <router-view v-slot="{ Component }">
        <transition name="fade" mode="out-in">
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
  </div>
</template>

<style scoped>
.app-layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: linear-gradient(135deg, #f0f4ff 0%, #f5f3ff 50%, #f0f9ff 100%);
}

.island-nav {
  position: fixed;
  top: 16px;
  left: 50%;
  transform: translateX(-50%) scale(1);
  z-index: 200;
  padding: 8px 16px;
  border-radius: 24px;
  background: rgba(255, 255, 255, 0.75);
  backdrop-filter: blur(24px);
  -webkit-backdrop-filter: blur(24px);
  border: 1px solid rgba(255, 255, 255, 0.6);
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.08);
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
  pointer-events: none;
  min-width: 140px;
}

.island-nav:hover {
  transform: translateX(-50%) scale(1.03);
  box-shadow: 0 16px 48px rgba(99, 102, 241, 0.18);
  border-color: rgba(99, 102, 241, 0.3);
}

.island-nav.collapsed {
  padding: 6px 12px;
  min-width: auto;
}

.island-inner {
  display: flex;
  align-items: center;
  gap: 8px;
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
  pointer-events: auto;
}

.island-left {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 12px;
  transition: all 0.3s ease;
}

.island-left:hover {
  background: rgba(99, 102, 241, 0.08);
}

.logo-icon {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 4px 12px rgba(99, 102, 241, 0.3);
}

.logo-text {
  font-size: 15px;
  font-weight: 700;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  white-space: nowrap;
  opacity: 1;
  transform: translateX(0);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.island-nav.collapsed .logo-text {
  opacity: 0;
  transform: translateX(-8px);
  pointer-events: none;
}

.island-center {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  border-radius: 14px;
  background: rgba(0, 0, 0, 0.03);
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
}

.island-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  border-radius: 12px;
  cursor: pointer;
  color: #64748b;
  font-size: 12px;
  font-weight: 500;
  transition: all 0.35s cubic-bezier(0.4, 0, 0.2, 1);
  position: relative;
  transform: translateY(0);
}

.island-item:hover {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
  transform: translateY(-2px);
}

.island-item.active {
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.2), rgba(139, 92, 246, 0.15));
  color: #6366f1;
  box-shadow: 0 4px 16px rgba(99, 102, 241, 0.25);
  transform: translateY(-1px);
}

.island-item.active::before {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  border-radius: 12px;
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.1), transparent);
  animation: shimmer 2s ease-in-out infinite;
}

.island-label {
  white-space: nowrap;
  opacity: 1;
  transform: translateX(0);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.island-nav.collapsed .island-label {
  opacity: 0;
  transform: translateX(-4px);
  pointer-events: none;
}

.island-nav.collapsed .island-item {
  padding: 6px;
}

.active-indicator {
  position: absolute;
  bottom: 4px;
  left: 50%;
  transform: translateX(-50%);
  width: 6px;
  height: 6px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  border-radius: 50%;
  animation: pulse 1.5s ease-in-out infinite;
  box-shadow: 0 0 8px rgba(99, 102, 241, 0.5);
}

.island-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.user-menu-trigger {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.3s ease;
}

.user-menu-trigger:hover {
  background: rgba(99, 102, 241, 0.08);
}

.user-avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.2), rgba(139, 92, 246, 0.2));
  display: flex;
  align-items: center;
  justify-content: center;
  color: #6366f1;
}

.user-name {
  font-size: 13px;
  font-weight: 500;
  color: #334155;
  white-space: nowrap;
}

.credits-badge {
  font-size: 11px;
  font-weight: 600;
  color: #f59e0b;
  padding: 2px 8px;
  background: rgba(251, 191, 36, 0.1);
  border-radius: 10px;
}

.user-menu-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 400;
}

.user-menu {
  position: fixed;
  top: 72px;
  right: 20px;
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(20px);
  border-radius: 16px;
  padding: 12px;
  box-shadow: 0 12px 48px rgba(0, 0, 0, 0.1);
  opacity: 0;
  transform: translateY(-10px);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  z-index: 401;
  min-width: 220px;
  pointer-events: none;
}

.user-menu.open {
  opacity: 1;
  transform: translateY(0);
  pointer-events: auto;
}

.user-menu-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px;
}

.user-menu-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.2), rgba(139, 92, 246, 0.2));
  display: flex;
  align-items: center;
  justify-content: center;
  color: #6366f1;
}

.user-menu-info {
  display: flex;
  flex-direction: column;
}

.user-menu-name {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
}

.user-menu-email {
  font-size: 12px;
  color: #64748b;
}

.user-menu-divider {
  height: 1px;
  background: rgba(0, 0, 0, 0.05);
  margin: 8px 0;
}

.user-menu-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  cursor: pointer;
  font-size: 14px;
  color: #475569;
  transition: all 0.2s ease;
}

.user-menu-item:hover {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
}

.user-menu-item.logout:hover {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}

.mobile-menu-btn {
  display: none;
  width: 32px;
  height: 32px;
  background: rgba(0, 0, 0, 0.03);
  border: none;
  border-radius: 8px;
  color: #475569;
  cursor: pointer;
  transition: all 0.3s ease;
}

.mobile-menu-btn:hover {
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
}

.content {
  flex: 1;
  padding: 20px;
  padding-top: 120px;
  max-width: 1400px;
  width: 100%;
  margin: 0 auto;
  box-sizing: border-box;
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.25s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.mobile-menu-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.3);
  z-index: 300;
  backdrop-filter: blur(4px);
}

.mobile-menu {
  position: fixed;
  top: 80px;
  left: 50%;
  transform: translateX(-50%) translateY(-20px);
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(20px);
  border-radius: 20px;
  padding: 8px;
  box-shadow: 0 12px 48px rgba(0, 0, 0, 0.1);
  opacity: 0;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  z-index: 301;
  min-width: 200px;
  pointer-events: none;
}

.mobile-menu.open {
  transform: translateX(-50%) translateY(0);
  opacity: 1;
  pointer-events: auto;
}

.mobile-menu-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-radius: 12px;
  cursor: pointer;
  color: #475569;
  font-size: 14px;
  font-weight: 500;
  transition: all 0.2s ease;
}

.mobile-menu-item:hover {
  background: rgba(99, 102, 241, 0.08);
}

.mobile-menu-item.active {
  background: rgba(99, 102, 241, 0.15);
  color: #6366f1;
}

.mobile-menu-divider {
  height: 1px;
  background: rgba(0, 0, 0, 0.05);
  margin: 8px 12px;
}

.mobile-menu-item.logout:hover {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}

@keyframes pulse {
  0%, 100% {
    opacity: 1;
    transform: translateX(-50%) scale(1);
    box-shadow: 0 0 8px rgba(99, 102, 241, 0.5);
  }
  50% {
    opacity: 0.6;
    transform: translateX(-50%) scale(1.4);
    box-shadow: 0 0 16px rgba(99, 102, 241, 0.8);
  }
}

@keyframes shimmer {
  0% {
    transform: translateX(-100%);
    opacity: 0.5;
  }
  50% {
    opacity: 1;
  }
  100% {
    transform: translateX(100%);
    opacity: 0.5;
  }
}

@keyframes blink {
  0%, 100% {
    opacity: 1;
  }
  50% {
    opacity: 0.3;
  }
}

@media (max-width: 768px) {
  .island-center {
    display: none;
  }
  
  .island-right {
    display: flex;
  }
  
  .mobile-menu-btn {
    display: flex;
    align-items: center;
    justify-content: center;
  }
  
  .content {
    padding: 16px;
    padding-top: 70px;
  }
}
</style>