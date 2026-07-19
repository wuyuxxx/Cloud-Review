<script setup>
import { ref, onMounted, onUnmounted } from 'vue';
import { useRouter } from 'vue-router';
import { ElIcon, ElEmpty } from 'element-plus';
import { Document, ArrowRight, FolderOpened, TrendCharts, User, Medal, View } from '@element-plus/icons-vue';
import { request } from '../utils/request';

const router = useRouter();
const stats = ref({});
const loading = ref(true);
const cardsWrapperRef = ref(null);

const fetchStats = async () => {
  try {
    const res = await request.get('/api/stats');
    stats.value = res || {};
  } catch (e) {
    console.error('获取统计数据失败', e);
    stats.value = {};
  }
};

const goToGrading = () => {
  router.push('/app/grading');
};

const goToReview = () => {
  router.push('/app/review');
};

const goToTasks = () => {
  router.push('/app/tasks');
};

const handleWheel = (e) => {
  if (cardsWrapperRef.value) {
    cardsWrapperRef.value.scrollLeft += e.deltaY;
    e.preventDefault();
  }
};

onMounted(() => {
  loading.value = true;
  fetchStats().finally(() => {
    loading.value = false;
  });
  if (cardsWrapperRef.value) {
    cardsWrapperRef.value.addEventListener('wheel', handleWheel, { passive: false });
  }
});

onUnmounted(() => {
  if (cardsWrapperRef.value) {
    cardsWrapperRef.value.removeEventListener('wheel', handleWheel);
  }
});
</script>

<template>
  <div class="home-page">
    <div class="quick-cards-section">
      <div class="section-header">
        <h2 class="section-title">功能入口</h2>
      </div>
      
      <div class="quick-cards-wrapper" ref="cardsWrapperRef">
        <div class="quick-card glass-card grading-card" @click="goToGrading">
          <div class="quick-card-inner">
            <div class="card-icon">
                <ElIcon :size="40" color="#6366f1">
                  <Document />
                </ElIcon>
              </div>
            <div class="card-content">
              <h3 class="card-title">评分流程</h3>
              <p class="card-desc">上传评分细则和报告，AI自动评分</p>
              <div class="card-stats">
                <span class="stat-num">{{ stats.total_tasks || 0 }}</span>
                <span class="stat-label">任务总数</span>
              </div>
            </div>
            <div class="card-arrow">
                <ElIcon :size="24" color="#6366f1">
                  <ArrowRight />
                </ElIcon>
              </div>
          </div>
        </div>

        <div class="quick-card glass-card review-card" @click="goToReview">
          <div class="quick-card-inner">
            <div class="card-icon">
                <ElIcon :size="40" color="#3b82f6">
                  <View />
                </ElIcon>
              </div>
            <div class="card-content">
              <h3 class="card-title">审阅工作台</h3>
              <p class="card-desc">查看AI评分，教师最终确认</p>
              <div class="card-stats">
                <span class="stat-num">{{ stats.pending_reviews || 0 }}</span>
                <span class="stat-label">待审阅</span>
              </div>
            </div>
            <div class="card-arrow">
                <ElIcon :size="24" color="#3b82f6">
                  <ArrowRight />
                </ElIcon>
              </div>
          </div>
        </div>

        <div class="quick-card glass-card tasks-card" @click="goToTasks">
          <div class="quick-card-inner">
            <div class="card-icon">
                <ElIcon :size="40" color="#10b981">
                  <FolderOpened />
                </ElIcon>
              </div>
            <div class="card-content">
              <h3 class="card-title">任务管理</h3>
              <p class="card-desc">查看所有任务和历史记录</p>
              <div class="card-stats">
                <span class="stat-num">{{ stats.scored_reports || 0 }}</span>
                <span class="stat-label">已评分</span>
              </div>
            </div>
            <div class="card-arrow">
                <ElIcon :size="24" color="#10b981">
                  <ArrowRight />
                </ElIcon>
              </div>
          </div>
        </div>
      </div>
    </div>

    <div class="stats-section">
      <div class="section-header">
        <h2 class="section-title">数据概览</h2>
      </div>
      
      <div class="stats-grid">
        <div class="stat-card glass-card" @click="goToTasks">
          <div class="stat-icon purple-icon">
            <ElIcon :size="24" color="#6366f1">
              <FolderOpened />
            </ElIcon>
          </div>
          <div class="stat-content">
            <p class="stat-value">{{ stats.total_tasks || 0 }}</p>
            <p class="stat-label">任务总数</p>
          </div>
          <div class="stat-arrow">
            <ElIcon :size="16" color="#94a3b8">
              <ArrowRight />
            </ElIcon>
          </div>
        </div>
        
        <div class="stat-card glass-card" @click="goToGrading">
          <div class="stat-icon green-icon">
            <ElIcon :size="24" color="#10b981">
              <TrendCharts />
            </ElIcon>
          </div>
          <div class="stat-content">
            <p class="stat-value">{{ stats.scored_reports || 0 }}</p>
            <p class="stat-label">已评分报告</p>
          </div>
          <div class="stat-arrow">
            <ElIcon :size="16" color="#94a3b8">
              <ArrowRight />
            </ElIcon>
          </div>
        </div>
        
        <div class="stat-card glass-card" @click="goToReview">
          <div class="stat-icon blue-icon">
            <ElIcon :size="24" color="#3b82f6">
              <User />
            </ElIcon>
          </div>
          <div class="stat-content">
            <p class="stat-value">{{ stats.pending_reviews || 0 }}</p>
            <p class="stat-label">待审阅</p>
          </div>
          <div class="stat-arrow">
            <ElIcon :size="16" color="#94a3b8">
              <ArrowRight />
            </ElIcon>
          </div>
        </div>
        
        <div class="stat-card glass-card">
          <div class="stat-icon pink-icon">
            <ElIcon :size="24" color="#a855f7">
              <Medal />
            </ElIcon>
          </div>
          <div class="stat-content">
            <p class="stat-value">{{ stats.avg_score || 0 }}</p>
            <p class="stat-label">平均分</p>
          </div>
          <div class="stat-arrow">
            <ElIcon :size="16" color="#94a3b8">
              <ArrowRight />
            </ElIcon>
          </div>
        </div>
      </div>
    </div>

    <div class="scroll-hint">
      <ElIcon :size="14" color="#cbd5e1">
        <ArrowRight />
      </ElIcon>
      <span>横向滑动查看更多</span>
    </div>
  </div>
</template>

<style scoped>
.home-page {
  min-height: 100%;
  padding: 24px 0;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
  padding: 0 24px;
}

.section-title {
  font-size: 18px;
  font-weight: 600;
  color: #1e293b;
  margin: 0;
}

.scroll-hint {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin-top: 32px;
  margin-bottom: 24px;
  font-size: 10px;
  color: #e2e8f0;
}

.quick-cards-section {
  margin-bottom: 32px;
}

.quick-cards-wrapper {
  display: flex;
  gap: 24px;
  padding: 0 24px;
}

.quick-card {
  flex: 1;
  min-width: 220px;
  height: 150px;
  border-radius: 24px;
  position: relative;
  overflow: hidden;
  cursor: pointer;
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
  white-space: normal;
  animation: cardSlideIn 0.5s cubic-bezier(0.4, 0, 0.2, 1) forwards;
  opacity: 0;
}

.quick-card:nth-child(1) { animation-delay: 0.1s; }
.quick-card:nth-child(2) { animation-delay: 0.2s; }
.quick-card:nth-child(3) { animation-delay: 0.3s; }

.quick-card:hover {
  transform: translateY(-8px) scale(1.02);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.15);
}

.quick-card:active {
  transform: translateY(-2px) scale(0.98);
  transition: all 0.15s ease;
}

.grading-card .card-icon {
  background: rgba(99, 102, 241, 0.1);
}

.grading-card .card-arrow {
  background: rgba(99, 102, 241, 0.06);
}

.review-card .card-icon {
  background: rgba(59, 130, 246, 0.1);
}

.review-card .card-arrow {
  background: rgba(59, 130, 246, 0.06);
}

.tasks-card .card-icon {
  background: rgba(16, 185, 129, 0.1);
}

.tasks-card .card-arrow {
  background: rgba(16, 185, 129, 0.06);
}

.quick-card-inner {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 24px;
  height: 100%;
  box-sizing: border-box;
}

.card-icon {
  width: 56px;
  height: 56px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: all 0.3s ease;
}

.quick-card:hover .card-icon {
  transform: scale(1.08);
}

.card-content {
  flex: 1;
  min-width: 0;
}

.card-title {
  font-size: 18px;
  font-weight: 700;
  color: #1e293b;
  margin: 0;
}

.card-desc {
  font-size: 13px;
  color: #64748b;
  margin: 6px 0 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-stats {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.stat-num {
  font-size: 22px;
  font-weight: 700;
  color: #1e293b;
}

.stat-label {
  font-size: 12px;
  color: #94a3b8;
}

.card-arrow {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: all 0.3s ease;
}

.quick-card:hover .card-arrow {
  transform: translateX(8px);
}

.stats-section {
  padding: 0 24px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.stat-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 24px;
  cursor: pointer;
  transition: all 0.3s ease;
}

.stat-card:hover {
  transform: translateY(-4px);
}

.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.purple-icon {
  background: rgba(99, 102, 241, 0.1);
}

.green-icon {
  background: rgba(16, 185, 129, 0.1);
}

.blue-icon {
  background: rgba(59, 130, 246, 0.1);
}

.pink-icon {
  background: rgba(168, 85, 247, 0.1);
}

.stat-content {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: #1e293b;
  margin: 0;
  line-height: 1;
}

.stat-label {
  font-size: 13px;
  color: #64748b;
  margin: 6px 0 0;
}

.stat-arrow {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.03);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.3s ease;
}

.stat-card:hover .stat-arrow {
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
  transform: translateX(4px);
}

@media (max-width: 900px) {
  .quick-cards-wrapper {
    overflow-x: auto;
    overflow-y: hidden;
    padding: 0 16px 16px;
    gap: 16px;
    scrollbar-width: none;
    -ms-overflow-style: none;
  }
  
  .quick-cards-wrapper::-webkit-scrollbar {
    display: none;
  }
  
  .quick-card {
    flex: 0 0 260px;
    height: 140px;
  }
}

@media (max-width: 640px) {
  .home-page {
    padding: 16px 0;
  }
  
  .section-header {
    padding: 0 16px;
  }
  
  .quick-card {
    flex: 0 0 240px;
    height: 130px;
  }
  
  .stats-section {
    padding: 0 16px;
  }
  
  .stats-grid {
    grid-template-columns: 1fr;
  }
  
  .stat-card {
    padding: 20px;
  }
}

@keyframes cardSlideIn {
  0% {
    opacity: 0;
    transform: translateY(30px) scale(0.95);
  }
  100% {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

@media (max-width: 480px) {
  .quick-card {
    flex: 0 0 240px;
    height: 140px;
  }
  
  .card-icon {
    width: 50px;
    height: 50px;
  }
  
  .card-title {
    font-size: 16px;
  }
  
  .card-desc {
    font-size: 12px;
  }
  
  .stat-num {
    font-size: 18px;
  }
}
</style>