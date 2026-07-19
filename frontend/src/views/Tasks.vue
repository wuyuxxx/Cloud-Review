<script setup>
import { ref, onMounted, computed } from 'vue';
import { useRouter } from 'vue-router';
import { ElInput, ElTag, ElIcon, ElEmpty, ElButton, ElMessageBox } from 'element-plus';
import { Document, ArrowRight, Search, Clock, Files, CircleCheck, Warning, FolderOpened, Delete, ArrowLeft } from '@element-plus/icons-vue';
import { request } from '../utils/request';

const router = useRouter();
const tasks = ref([]);
const loading = ref(true);
const searchQuery = ref('');
const filterStatus = ref('all');

const statusOptions = [
  { value: 'all', label: '全部' },
  { value: 'pending', label: '待评分' },
  { value: 'processing', label: '评分中' },
  { value: 'completed', label: '已完成' },
  { value: 'failed', label: '失败' }
];

const filteredTasks = computed(() => {
  let result = tasks.value;
  
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase();
    result = result.filter(t => t.id.toLowerCase().includes(query));
  }
  
  if (filterStatus.value !== 'all') {
    result = result.filter(t => t.status === filterStatus.value);
  }
  
  return result;
});

const fetchTasks = async () => {
  try {
    const res = await request.get('/api/tasks');
    tasks.value = res || [];
  } catch (e) {
    console.error('获取任务失败', e);
    tasks.value = [];
  } finally {
    loading.value = false;
  }
};

const getStatusConfig = (status) => {
  const map = {
    pending: { text: '待评分', type: 'warning', icon: Clock },
    processing: { text: '评分中', type: 'primary', icon: Files },
    completed: { text: '已完成', type: 'success', icon: CircleCheck },
    failed: { text: '失败', type: 'danger', icon: Warning },
    rubric_confirmed: { text: '细则已确认', type: 'primary', icon: CircleCheck },
    reports_uploaded: { text: '报告已上传', type: 'primary', icon: Document }
  };
  return map[status] || { text: status, type: 'info', icon: Files };
};

const getProgress = (task) => {
  return task.total_reports ? Math.round((task.scored_count || 0) / task.total_reports * 100) : 0;
};

const goToReview = (taskId) => {
  router.push(`/app/review/${taskId}`);
};

const handleTaskClick = (task) => {
  if (task.status === 'completed') {
    goToReview(task.id);
  } else {
    goToGrading(task.id);
  }
};

const goToGrading = (taskId) => {
  if (taskId) {
    router.push(`/app/grading/${taskId}`);
  } else {
    router.push('/app/grading');
  }
};

const deleteTask = async (task) => {
  try {
    const taskName = task.task_name || task.id;
    await ElMessageBox.confirm(
      `确定要删除任务 "${taskName}" 吗？删除后无法恢复。`,
      '确认删除',
      {
        confirmButtonText: '确定删除',
        cancelButtonText: '取消',
        type: 'warning'
      }
    );
    await request.delete(`/api/task/${task.id}`);
    tasks.value = tasks.value.filter(t => t.id !== task.id);
  } catch (e) {
    if (e !== 'cancel') {
      console.error('删除任务失败', e);
    }
  }
};

const goBack = () => {
  router.push('/app');
};

onMounted(() => {
  fetchTasks();
});
</script>

<template>
  <div class="tasks-page">
    <div class="page-header glass-card">
      <div class="header-left">
        <button class="back-btn" @click="goBack">
          <ElIcon :size="18"><ArrowLeft /></ElIcon>
        </button>
        <div class="header-title">
          <h1 class="page-title">任务管理</h1>
          <p class="page-subtitle">查看和管理所有评分任务</p>
        </div>
      </div>
      <div class="header-right">
        <ElButton type="primary" @click="goToGrading()">
          <ElIcon :size="16"><Document /></ElIcon>
          新建任务
        </ElButton>
      </div>
    </div>

    <div class="filter-bar glass-card">
      <div class="search-wrapper">
        <ElInput
          v-model="searchQuery"
          placeholder="搜索任务ID..."
          prefix-icon="Search"
          size="small"
          class="search-input"
        />
      </div>
      <div class="filter-tags">
        <div
          v-for="opt in statusOptions"
          :key="opt.value"
          class="filter-tag"
          :class="{ active: filterStatus === opt.value }"
          @click="filterStatus = opt.value"
        >
          {{ opt.label }}
        </div>
      </div>
    </div>

    <div class="task-list">
      <div v-if="loading" class="loading-state">
        <div class="loading-spinner"></div>
        <p class="loading-text">加载任务中...</p>
      </div>
      
      <ElEmpty v-else-if="!filteredTasks.length" description="暂无任务" />
      
      <div
        v-for="(task, index) in filteredTasks"
        :key="task.id"
        class="task-card glass-card"
        :style="{ animationDelay: `${index * 0.05}s` }"
      >
        <div class="task-main" @click="handleTaskClick(task)">
          <div class="task-header">
            <div class="task-id-wrap">
                  <div class="task-id-icon">
                    <ElIcon :size="14" color="#6366f1">
                      <FolderOpened />
                    </ElIcon>
                  </div>
                  <span class="task-id">{{ task.task_name || task.id }}</span>
                  <span v-if="task.task_name" class="task-id-sub">{{ task.id }}</span>
                </div>
            <ElTag :type="getStatusConfig(task.status).type" size="small" effect="dark">
              <ElIcon :size="12" style="margin-right: 4px;">
                <component :is="getStatusConfig(task.status).icon" />
              </ElIcon>
              {{ getStatusConfig(task.status).text }}
            </ElTag>
          </div>
          
          <div class="task-body">
            <div class="task-info-row">
              <div class="info-item">
                <span class="info-label">报告进度</span>
                <span class="info-value">{{ task.scored_count || 0 }}/{{ task.total_reports || 0 }}</span>
              </div>
              <div class="info-item">
                <span class="info-label">创建时间</span>
                <span class="info-value">{{ new Date(task.created_at).toLocaleString('zh-CN', { 
                  year: 'numeric', 
                  month: '2-digit', 
                  day: '2-digit',
                  hour: '2-digit',
                  minute: '2-digit'
                }) }}</span>
              </div>
            </div>
            <div class="task-progress-wrap">
              <div class="progress-bar">
                <div 
                  class="progress-fill" 
                  :style="{ width: `${getProgress(task)}%` }"
                  :class="{ 
                    completed: getProgress(task) === 100,
                    processing: task.status === 'processing'
                  }"
                ></div>
              </div>
              <span class="progress-text">{{ getProgress(task) }}%</span>
            </div>
          </div>
          
          <div class="task-footer">
            <span class="task-hint">点击{{ task.status === 'completed' ? '进入审阅' : '继续评分' }}</span>
            <div class="footer-arrow">
              <ElIcon :size="16" color="#6366f1">
                <ArrowRight />
              </ElIcon>
            </div>
          </div>
        </div>
        
        <div class="task-actions">
          <button 
            class="action-btn secondary" 
            @click.stop="goToGrading(task.id)"
            title="继续评分"
          >
            <ElIcon :size="16"><Document /></ElIcon>
          </button>
          <button 
            class="action-btn danger" 
            @click.stop="deleteTask(task)"
            title="删除任务"
          >
            <ElIcon :size="16"><Delete /></ElIcon>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tasks-page {
  min-height: 100%;
  overflow: auto;
  padding: 24px;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px;
  margin-bottom: 20px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.back-btn {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: rgba(99, 102, 241, 0.08);
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #6366f1;
  cursor: pointer;
  transition: all 0.3s ease;
}

.back-btn:hover {
  background: rgba(99, 102, 241, 0.15);
}

.header-title {
  display: flex;
  flex-direction: column;
}

.page-title {
  font-size: 22px;
  font-weight: 700;
  color: #1e293b;
  margin: 0;
}

.page-subtitle {
  font-size: 13px;
  color: #64748b;
  margin: 4px 0 0;
}

.filter-bar {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 16px 20px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}

.search-wrapper {
  flex: 1;
  min-width: 200px;
  max-width: 320px;
}

.search-input {
  width: 100%;
}

.filter-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.filter-tag {
  padding: 8px 16px;
  border-radius: 16px;
  font-size: 12px;
  font-weight: 500;
  color: #64748b;
  background: rgba(0,0,0,0.04);
  cursor: pointer;
  transition: all 0.3s ease;
}

.filter-tag:hover {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
}

.filter-tag.active {
  background: rgba(99, 102, 241, 0.15);
  color: #6366f1;
}

.task-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 0;
}

.loading-spinner {
  width: 44px;
  height: 44px;
  border: 3px solid rgba(99, 102, 241, 0.1);
  border-top-color: #6366f1;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

.loading-text {
  font-size: 14px;
  color: #94a3b8;
  margin-top: 20px;
}

.task-card {
  display: flex;
  align-items: stretch;
  padding: 0;
  overflow: hidden;
  animation: fade-in-up 0.5s ease forwards;
  opacity: 0;
}

.task-main {
  flex: 1;
  padding: 20px;
  cursor: pointer;
}

.task-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.task-id-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
}

.task-id-icon {
  width: 28px;
  height: 28px;
  background: rgba(99, 102, 241, 0.1);
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.task-id {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
}

.task-id-sub {
  font-size: 11px;
  color: #94a3b8;
  font-family: monospace;
  margin-left: 8px;
}

.task-body {
  margin-bottom: 14px;
}

.task-info-row {
  display: flex;
  gap: 32px;
  margin-bottom: 12px;
}

.info-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.info-label {
  font-size: 11px;
  color: #94a3b8;
}

.info-value {
  font-size: 14px;
  color: #475569;
}

.task-progress-wrap {
  display: flex;
  align-items: center;
  gap: 12px;
}

.progress-bar {
  flex: 1;
  height: 8px;
  background: rgba(0,0,0,0.04);
  border-radius: 4px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #6366f1, #8b5cf6);
  border-radius: 4px;
  transition: width 0.5s ease;
}

.progress-fill.completed {
  background: linear-gradient(90deg, #10b981, #34d399);
}

.progress-fill.processing {
  background: linear-gradient(90deg, #6366f1, #8b5cf6);
  animation: shimmer 1.5s infinite;
}

.progress-text {
  font-size: 14px;
  font-weight: 600;
  color: #64748b;
  min-width: 44px;
  text-align: right;
}

.task-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 14px;
  border-top: 1px solid rgba(0,0,0,0.04);
}

.task-hint {
  font-size: 12px;
  color: #94a3b8;
}

.footer-arrow {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: rgba(99, 102, 241, 0.06);
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.3s ease;
}

.task-main:hover .footer-arrow {
  background: rgba(99, 102, 241, 0.15);
  transform: translateX(6px);
}

.task-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 16px;
  border-left: 1px solid rgba(0,0,0,0.04);
  background: rgba(0,0,0,0.02);
}

.action-btn {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.3s ease;
}

.action-btn.secondary {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
}

.action-btn.secondary:hover {
  background: rgba(99, 102, 241, 0.15);
}

.action-btn.danger {
  background: rgba(239, 68, 68, 0.08);
  color: #ef4444;
}

.action-btn.danger:hover {
  background: rgba(239, 68, 68, 0.15);
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

@keyframes fade-in-up {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes shimmer {
  0% {
    background-position: -200% 0;
  }
  100% {
    background-position: 200% 0;
  }
}

:deep(.el-empty__description) {
  color: #94a3b8;
}

@media (max-width: 640px) {
  .filter-bar {
    flex-direction: column;
    align-items: stretch;
  }
  
  .search-wrapper {
    max-width: none;
  }
  
  .filter-tags {
    justify-content: center;
  }
  
  .task-info-row {
    flex-direction: column;
    gap: 12px;
  }
}
</style>