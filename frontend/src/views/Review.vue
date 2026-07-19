<script setup>import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElButton, ElInput, ElMessage, ElTag, ElIcon, ElSlider, ElEmpty, ElSelect, ElOption, ElUpload } from 'element-plus';
import { ArrowLeft, ArrowRight, CircleCheck, Refresh, User, Document, ChatDotRound, Search, ArrowUp, ArrowDown, Minus, Download, Upload } from '@element-plus/icons-vue';
import { request } from '../utils/request';
import { renderAsync } from 'docx-preview';
import * as XLSX from 'xlsx';
import * as pdfjsLib from 'pdfjs-dist';
pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/4.0.379/pdf.worker.min.js';

const teacherExcelFile = ref(null);
const teacherExcelFilename = ref('');
const exporting = ref(false);

const handleTeacherExcelUpload = async (file) => {
  teacherExcelFile.value = file;
  try {
    const formData = new FormData();
    const fileObj = file.raw || file;
    formData.append('file', fileObj);
    
    await request.post(`/api/upload-teacher-excel/${taskId.value}`, formData);
    teacherExcelFilename.value = file.name;
    ElMessage.success('成绩表模板上传成功');
  } catch (e) {
    ElMessage.error('上传失败，请重试');
    console.error('上传失败', e);
  }
  
  return false;
};

const exportExcel = async () => {
  exporting.value = true;
  try {
    const response = await request.get(`/api/download/${taskId.value}`, {
      responseType: 'blob'
    });
    
    const blob = new Blob([response.data], { 
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' 
    });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `评分结果_${taskId.value}.xlsx`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);
    
    ElMessage.success('成绩表导出成功');
  } catch (e) {
    ElMessage.error('导出失败，请检查是否有评分数据');
    console.error('导出失败', e);
  } finally {
    exporting.value = false;
  }
};
const route = useRoute();
const router = useRouter();
const taskId = computed(() => route.params.taskId || '');
const reports = ref([]);
const tasks = ref([]);
const currentIndex = ref(0);
const loading = ref(true);
const saving = ref(false);
const expandedDimension = ref(null);
const filterStatus = ref('all');
const searchKeyword = ref('');
const contentTab = ref('preview');
const previewLoading = ref(false);
const previewError = ref('');
const previewContainerRef = ref(null);
const previewContentRendered = ref(false);
const previewEmpty = ref(false);
const previewCache = ref({});
const downloadUrl = computed(() => {
  if (!currentReport.value?.report_id) return '';
  return `/api/download-report/${taskId.value}/${currentReport.value.report_id}`;
});
const fileType = computed(() => {
  const name = currentReport.value?.filename || currentReport.value?.report_name || '';
  const ext = name.split('.').pop()?.toLowerCase() || '';
  if (['docx', 'doc'].includes(ext)) return 'word';
  if (['xlsx', 'xls'].includes(ext)) return 'excel';
  if (['pdf'].includes(ext)) return 'pdf';
  return 'other';
});
const currentReport = computed(() => reports.value[currentIndex.value] || null);
const isFirst = computed(() => currentIndex.value === 0);
const isLast = computed(() => currentIndex.value === reports.value.length - 1);
const reviewedCount = computed(() => reports.value.filter(r => r.reviewed).length);
const filteredReports = computed(() => {
 let result = reports.value;
 if (filterStatus.value === 'reviewed') {
 result = result.filter(r => r.reviewed);
 } else if (filterStatus.value === 'unreviewed') {
 result = result.filter(r => !r.reviewed);
 }
 if (searchKeyword.value.trim()) {
 const keyword = searchKeyword.value.toLowerCase();
 result = result.filter(r => 
 (r.student_name && r.student_name.toLowerCase().includes(keyword)) ||
 (r.report_name && r.report_name.toLowerCase().includes(keyword))
 );
 }
 return result;
});
const getScoreColor = (score) => {
 if (score >= 90)
 return '#10b981';
 if (score >= 80)
 return '#3b82f6';
 if (score >= 60)
 return '#f59e0b';
 return '#ef4444';
};
const getScoreStatus = (score) => {
 if (score >= 90)
 return '优秀';
 if (score >= 80)
 return '良好';
 if (score >= 60)
 return '及格';
 return '不及格';
};
const getStatusTag = (report) => {
 if (report.reviewed)
 return { type: 'success', text: '已审阅' };
 const score = report.final_score || report.ai_score || 0;
 if (score < 60)
 return { type: 'danger', text: '需关注' };
 if (score >= 90)
 return { type: 'success', text: '高分' };
 return { type: 'info', text: '待审阅' };
};
const fetchReports = async () => {
 loading.value = true;
 try {
 const res = await request.get(`/api/reports/${taskId.value}`);
 console.log('API reports data:', JSON.stringify(res, null, 2));
 reports.value = res || [];
 currentIndex.value = 0;
 }
 catch (e) {
 console.error('获取报告失败', e);
 reports.value = [];
 }
 finally {
 loading.value = false;
 if (contentTab.value === 'preview') {
 await nextTick();
 await loadPreview();
 }
 }
};
const loadPreview = async (useCache = true) => {
 if (!downloadUrl.value) {
 console.log('loadPreview: downloadUrl is empty');
 return;
 }
 
 const container = previewContainerRef.value;
 if (!container) {
 console.log('loadPreview: container is null');
 return;
 }
 
 const cacheKey = downloadUrl.value;
 if (useCache && previewCache.value[cacheKey]) {
 console.log('loadPreview: using cache');
 container.innerHTML = previewCache.value[cacheKey];
 previewLoading.value = false;
 previewContentRendered.value = true;
 previewEmpty.value = container.innerHTML.trim() === '';
 return;
 }
 
 previewLoading.value = true;
 previewError.value = '';
 previewContentRendered.value = false;
 previewEmpty.value = false;
 container.innerHTML = '';
 
 try {
 const response = await axios.get(downloadUrl.value, {
 responseType: 'blob',
 timeout: 30000,
 });
 
 const blob = response.data;
 
 if (fileType.value === 'word') {
 try {
 const styleContainer = document.createElement('style');
 container.appendChild(styleContainer);
 await renderAsync(blob, container, styleContainer, {
 className: 'docx-preview',
 inWrapper: true,
 ignoreWidth: false,
 ignoreHeight: false,
 ignoreFonts: false,
 breakPages: true,
 debug: false,
 });
 } catch (renderError) {
 console.error('docx-preview render error:', renderError);
 container.innerHTML = `<div style="text-align:center;padding:40px;">
 <p style="color:#ef4444;margin-bottom:12px;">Word文档渲染失败</p>
 <p style="font-size:12px;color:#94a3b8;margin-bottom:16px;">正在显示报告原文...</p>
 <pre style="text-align:left;background:#f8fafc;padding:16px;border-radius:8px;font-size:12px;color:#475569;max-height:400px;overflow:auto;">${currentReport.value?.text_content || '暂无内容'}</pre>
 </div>`;
 }
 } else if (fileType.value === 'excel') {
 try {
 const arrayBuffer = await blob.arrayBuffer();
 const workbook = XLSX.read(arrayBuffer, { type: 'array' });
 const worksheet = workbook.Sheets[workbook.SheetNames[0]];
 const htmlStr = XLSX.utils.sheet_to_html(worksheet);
 container.innerHTML = `<div style="overflow:auto;">${htmlStr}</div>`;
 } catch (e) {
 console.error('excel preview error:', e);
 container.innerHTML = `<div style="text-align:center;padding:40px;">
 <p style="color:#ef4444;margin-bottom:12px;">Excel预览失败</p>
 <button onclick="window.location.reload()" style="padding:8px 20px;background:#6366f1;color:white;border:none;border-radius:8px;cursor:pointer;">重试</button>
 </div>`;
 }
 } else if (fileType.value === 'pdf') {
 try {
 const arrayBuffer = await blob.arrayBuffer();
 const pdf = await pdfjsLib.getDocument({ data: arrayBuffer }).promise;
 for (let i = 1; i <= pdf.numPages; i++) {
 const page = await pdf.getPage(i);
 const viewport = page.getViewport({ scale: 1.5 });
 const canvas = document.createElement('canvas');
 const context = canvas.getContext('2d');
 canvas.height = viewport.height;
 canvas.width = viewport.width;
 await page.render({ canvasContext: context, viewport }).promise;
 container.appendChild(canvas);
 }
 } catch (e) {
 console.error('pdf preview error:', e);
 container.innerHTML = `<div style="text-align:center;padding:40px;">
 <p style="color:#ef4444;margin-bottom:12px;">PDF预览失败</p>
 <p style="font-size:12px;color:#94a3b8;margin-bottom:16px;">正在显示报告原文...</p>
 <pre style="text-align:left;background:#f8fafc;padding:16px;border-radius:8px;font-size:12px;color:#475569;max-height:400px;overflow:auto;">${currentReport.value?.text_content || '暂无内容'}</pre>
 </div>`;
 }
 } else {
 container.innerHTML = '<p style="color:#94a3b8;text-align:center;padding:40px;">不支持的文件格式，请查看报告原文</p>';
 }
 
 if (container.innerHTML.trim() === '') {
 previewEmpty.value = true;
 } else {
 previewEmpty.value = false;
 previewCache.value[cacheKey] = container.innerHTML;
 if (Object.keys(previewCache.value).length > 10) {
 const oldestKey = Object.keys(previewCache.value)[0];
 delete previewCache.value[oldestKey];
 }
 }
 previewContentRendered.value = true;
 } catch (error) {
 console.error('预览加载失败', error);
 previewError.value = '预览加载失败，请查看报告原文';
 previewContentRendered.value = true;
 } finally {
 previewLoading.value = false;
 }
};
watch([currentIndex, contentTab], async () => {
 if (contentTab.value === 'preview') {
 await nextTick();
 await loadPreview();
 }
});
const prevReport = () => {
 if (currentIndex.value > 0) {
 currentIndex.value--;
 }
};
const nextReport = () => {
 if (currentIndex.value < reports.value.length - 1) {
 currentIndex.value++;
 }
};
const goToReport = (index) => {
 currentIndex.value = index;
};
const saveScore = async () => {
 if (!currentReport.value)
 return;
 saving.value = true;
 try {
 await request.put(`/api/reports/${currentReport.value.id}`, {
 final_score: currentReport.value.final_score,
 final_comments: currentReport.value.final_comments,
 reviewed: true
 });
 currentReport.value.reviewed = true;
 ElMessage.success('评分已保存！');
 if (!isLast.value) {
 setTimeout(() => nextReport(), 500);
 }
 }
 catch (e) {
 ElMessage.error('保存失败，请重试');
 }
 finally {
 saving.value = false;
 }
};
const quickScore = (score) => {
 if (currentReport.value) {
 currentReport.value.final_score = score;
 }
};
const getScoreDiff = (aiScore, finalScore) => {
 const diff = finalScore - aiScore;
 if (diff > 0)
 return { type: 'up', value: `+${diff}` };
 if (diff < 0)
 return { type: 'down', value: diff };
 return { type: 'same', value: '0' };
};
const handleKeydown = (e) => {
 if (e.ctrlKey && e.key === 's') {
 e.preventDefault();
 saveScore();
 }
 if (e.key === 'ArrowLeft') {
 e.preventDefault();
 prevReport();
 }
 if (e.key === 'ArrowRight') {
 e.preventDefault();
 nextReport();
 }
};

const fetchTasks = async () => {
  try {
    const res = await request.get('/api/tasks');
    tasks.value = res || [];
  } catch (e) {
    console.error('获取任务列表失败', e);
    tasks.value = [];
  }
};

const selectTask = (taskId) => {
  router.push(`/app/review/${taskId}`);
};

watch(taskId, async (newTaskId) => {
  if (newTaskId) {
    await fetchReports();
  } else {
    await fetchTasks();
    loading.value = false;
  }
});

onMounted(() => {
  window.addEventListener('keydown', handleKeydown);
  if (taskId.value) {
    fetchReports();
  } else {
    fetchTasks();
    loading.value = false;
  }
});

onUnmounted(() => {
 window.removeEventListener('keydown', handleKeydown);
});
</script>

<template>
  <div class="review-page">
    <div v-if="!taskId" class="task-select-page">
      <div class="task-select-header glass-card">
        <h1 class="task-select-title">选择审阅任务</h1>
        <p class="task-select-desc">请选择一个已完成评分的任务进行审阅</p>
      </div>
      <div class="task-list">
        <div 
          v-for="task in tasks" 
          :key="task.id" 
          class="task-card glass-card"
          @click="task.status === 'completed' && selectTask(task.id)"
          :class="{ disabled: task.status !== 'completed' }"
        >
          <div class="task-info">
            <h3 class="task-name">{{ task.task_name }}</h3>
            <p class="task-course">{{ task.course_name }}</p>
            <div class="task-meta">
              <span class="task-stat">{{ task.total_reports }} 份报告</span>
              <span class="task-stat">{{ task.reviewed_count }}/{{ task.scored_count }} 已审阅</span>
            </div>
          </div>
          <div class="task-status">
            <ElTag :type="task.status === 'completed' ? 'success' : 'info'">
              {{ task.status === 'completed' ? '可审阅' : task.status === 'processing' ? '评分中' : '待评分' }}
            </ElTag>
          </div>
        </div>
        <div v-if="tasks.length === 0" class="empty-state">
          <ElEmpty description="暂无任务，请先创建评分任务" />
        </div>
      </div>
    </div>

    <div v-else>
      <div class="page-header glass-card">
        <div class="header-left">
          <ElButton class="back-btn" @click="router.push('/app/review')">
            <ElIcon :size="18">
              <ArrowLeft />
            </ElIcon>
            返回选择任务
          </ElButton>
          <div class="header-title">
            <h1 class="page-title">审阅工作台</h1>
            <p class="page-subtitle">任务 ID: {{ taskId }} | {{ reviewedCount }}/{{ reports.length }} 已审阅</p>
          </div>
        </div>
      <div class="header-right">
        <div class="excel-actions">
          <ElUpload 
            :show-file-list="false" 
            :accept="'.xlsx,.xls'" 
            :before-upload="handleTeacherExcelUpload"
            class="upload-btn-wrapper"
          >
            <ElButton :disabled="exporting" class="excel-btn upload-btn">
              <ElIcon :size="16">
                <Upload />
              </ElIcon>
              {{ teacherExcelFilename ? '重新上传模板' : '上传成绩表模板' }}
            </ElButton>
          </ElUpload>
          <ElButton 
            type="primary" 
            :loading="exporting" 
            class="excel-btn download-btn"
            @click="exportExcel"
          >
            <ElIcon :size="16">
              <Download />
            </ElIcon>
            导出成绩表
          </ElButton>
        </div>
        <ElButton class="refresh-btn" @click="fetchReports">
          <ElIcon :size="18">
            <Refresh />
          </ElIcon>
          刷新
        </ElButton>
      </div>
    </div>

    <div class="workspace">
      <div class="left-panel glass-card">
        <div class="panel-header">
          <div class="panel-title-wrap">
            <ElIcon :size="18" color="#6366f1">
              <User />
            </ElIcon>
            <h2 class="panel-title">学生列表</h2>
          </div>
          <span class="panel-count">{{ filteredReports.length }}/{{ reports.length }}</span>
        </div>
        
        <div class="filter-section">
          <div class="search-box">
            <ElIcon :size="16" color="#94a3b8">
              <Search />
            </ElIcon>
            <input 
              v-model="searchKeyword" 
              type="text" 
              placeholder="搜索学生或报告..."
              class="search-input"
            />
          </div>
          <div class="filter-select">
            <ElSelect 
              v-model="filterStatus" 
              size="small" 
              class="status-select"
              placeholder="筛选"
            >
              <ElOption label="全部" value="all" />
              <ElOption label="待审阅" value="unreviewed" />
              <ElOption label="已审阅" value="reviewed" />
            </ElSelect>
          </div>
        </div>
        
        <div class="student-list">
          <div v-if="loading" class="list-loading">
            <div class="skeleton-item" v-for="i in 5" :key="i">
              <div class="skeleton-avatar"></div>
              <div class="skeleton-content">
                <div class="skeleton-line skeleton-line-name"></div>
                <div class="skeleton-line skeleton-line-report"></div>
              </div>
              <div class="skeleton-score"></div>
            </div>
          </div>
          
          <ElEmpty v-else-if="!filteredReports.length" description="暂无匹配数据" />
          
          <div
            v-for="(report, index) in filteredReports"
            :key="report.id"
            class="student-item"
            :class="{ 
              active: currentReport && currentReport.id === report.id,
              reviewed: report.reviewed,
              'need-attention': !report.reviewed && (report.final_score || report.ai_score || 0) < 60
            }"
            @click="goToReport(reports.indexOf(report))"
          >
            <div class="student-info">
              <div class="student-avatar" :class="{ 'need-attention': !report.reviewed && (report.final_score || report.ai_score || 0) < 60 }">
                {{ report.student_name ? report.student_name.charAt(0) : '?' }}
              </div>
              <div class="student-detail">
                <p class="student-name">{{ report.student_name || '未知学生' }}</p>
                <p class="student-report">{{ report.report_name || '未知报告' }}</p>
              </div>
            </div>
            <div class="student-score">
              <span 
                class="score-value" 
                :style="{ color: getScoreColor(report.final_score || report.ai_score || 0) }"
              >
                {{ report.final_score || report.ai_score || '-' }}
              </span>
              <ElTag 
                :type="getStatusTag(report).type" 
                size="small" 
                class="status-tag"
              >
                {{ getStatusTag(report).text }}
              </ElTag>
            </div>
          </div>
        </div>
      </div>

      <div class="center-panel glass-card">
        <div class="panel-header">
          <div class="panel-title-wrap">
            <ElIcon :size="18" color="#3b82f6">
              <Document />
            </ElIcon>
            <h2 class="panel-title">报告内容</h2>
          </div>
        </div>
        
        <div class="report-content">
          <div v-if="loading" class="content-loading">
            <div class="loading-spinner"></div>
            <p>加载报告中...</p>
          </div>
          
          <div v-else-if="!currentReport" class="content-empty">
            <ElEmpty description="请选择一份报告查看" />
          </div>
          
          <div v-else class="report-body">
            <div class="report-meta">
              <div class="meta-item">
                <span class="meta-label">学生姓名</span>
                <span class="meta-value">{{ currentReport.student_name }}</span>
              </div>
              <div class="meta-item">
                <span class="meta-label">报告名称</span>
                <span class="meta-value">{{ currentReport.report_name }}</span>
              </div>
            </div>
            
            <div class="content-tabs">
              <div 
                class="tab-item" 
                :class="{ active: contentTab === 'preview' }"
                @click="contentTab = 'preview'"
              >
                在线预览
              </div>
              <div 
                class="tab-item" 
                :class="{ active: contentTab === 'original' }"
                @click="contentTab = 'original'"
              >
                报告原文
              </div>
              <div 
                class="tab-item" 
                :class="{ active: contentTab === 'summary' }"
                @click="contentTab = 'summary'"
              >
                AI摘要
              </div>
            </div>
            
            <div class="content-text" v-if="contentTab === 'preview'">
              <div class="preview-container" v-if="currentReport.report_id">
                <div v-if="previewLoading" class="preview-loading">
                  <div class="loading-spinner"></div>
                  <p>加载预览中...</p>
                </div>
                <div v-else-if="previewError" class="preview-error">
                  <p>{{ previewError }}</p>
                  <p style="font-size:12px;color:#94a3b8;margin-top:10px;">正在显示报告原文...</p>
                  <pre class="original-text" style="margin-top:10px;">{{ currentReport.text_content }}</pre>
                </div>
                <div v-else-if="!previewContentRendered" class="preview-error">
                  <p>预览加载中...</p>
                </div>
                <div v-else-if="previewEmpty" class="preview-error">
                  <p style="font-size:12px;color:#94a3b8;">文档预览内容为空，显示报告原文...</p>
                  <pre class="original-text" style="margin-top:10px;">{{ currentReport.text_content }}</pre>
                </div>
                <div v-else ref="previewContainerRef" class="preview-content"></div>
              </div>
              <p v-else class="no-summary">暂无报告文件</p>
            </div>
            
            <div class="content-text" v-else-if="contentTab === 'original'">
              <pre v-if="currentReport.text_content" class="original-text">{{ currentReport.text_content }}</pre>
              <p v-else class="no-summary">暂无原文内容</p>
            </div>
            
            <div class="content-text" v-else>
              <p v-if="currentReport.ai_summary_comment">{{ currentReport.ai_summary_comment }}</p>
              <p v-else class="no-summary">暂无摘要内容</p>
            </div>
          </div>
        </div>
      </div>

      <div class="right-panel glass-card">
        <div class="panel-header">
          <div class="panel-title-wrap">
            <ElIcon :size="18" color="#a855f7">
              <ChatDotRound />
            </ElIcon>
            <h2 class="panel-title">评分调整</h2>
          </div>
          <ElTag v-if="currentReport?.reviewed" type="success" size="small">已审阅</ElTag>
        </div>
        
        <div class="score-panel">
          <div v-if="loading" class="panel-loading">
            <div class="loading-spinner"></div>
          </div>
          
          <div v-else-if="!currentReport" class="panel-empty">
            <ElEmpty description="请选择报告" />
          </div>
          
          <div v-else class="score-body">
            <div class="score-header">
              <div class="ai-score">
                <p class="score-label">AI 评分</p>
                <p 
                  class="score-number" 
                  :style="{ color: getScoreColor(currentReport.ai_score || 0) }"
                >
                  {{ currentReport.ai_score || '-' }}
                </p>
                <span class="score-status">{{ getScoreStatus(currentReport.ai_score || 0) }}</span>
              </div>
              <div class="score-divider"></div>
              <div class="final-score">
                <p class="score-label">最终分数</p>
                <p 
                  class="score-number" 
                  :style="{ color: getScoreColor(currentReport.final_score || currentReport.ai_score || 0) }"
                >
                  {{ currentReport.final_score || currentReport.ai_score || '-' }}
                </p>
                <div class="score-diff" :class="getScoreDiff(currentReport.ai_score || 0, currentReport.final_score || currentReport.ai_score || 0).type">
                  <ElIcon :size="14">
                    <component :is="getScoreDiff(currentReport.ai_score || 0, currentReport.final_score || currentReport.ai_score || 0).type === 'up' ? ArrowUp : getScoreDiff(currentReport.ai_score || 0, currentReport.final_score || currentReport.ai_score || 0).type === 'down' ? ArrowDown : Minus" />
                  </ElIcon>
                  {{ getScoreDiff(currentReport.ai_score || 0, currentReport.final_score || currentReport.ai_score || 0).value }}
                </div>
              </div>
            </div>

            <div class="slider-section">
              <div class="slider-label">调整分数</div>
              <div class="quick-score-buttons">
                <button 
                  v-for="score in [60, 70, 80, 85, 90, 95]" 
                  :key="score"
                  class="quick-btn"
                  :class="{ active: (currentReport.final_score || currentReport.ai_score || 0) === score }"
                  @click="quickScore(score)"
                >
                  {{ score }}
                </button>
              </div>
              <ElSlider
                v-model="currentReport.final_score"
                :min="0"
                :max="100"
                :step="0.5"
                :show-input="true"
                :show-input-controls="false"
                class="custom-slider"
              />
            </div>

            <div class="dimensions-section">
              <div class="section-title">评分维度详情</div>
              <div 
                v-for="(dim, index) in currentReport.dimensions" 
                :key="index"
                class="dimension-card"
                :class="{ expanded: expandedDimension === index }"
              >
                <div class="dimension-header" @click="expandedDimension = expandedDimension === index ? null : index">
                  <div class="dimension-info">
                    <span class="dimension-name">{{ dim.dimension }}</span>
                    <span class="dimension-weight">{{ dim.weight }}%</span>
                  </div>
                  <div class="dimension-score">
                    <span :style="{ color: getScoreColor(dim.final_score || dim.ai_score) }">{{ dim.final_score || dim.ai_score }}</span>
                  </div>
                </div>
                <div v-if="expandedDimension === index" class="dimension-detail">
                  <p class="detail-label">AI 评语</p>
                  <p class="detail-text">{{ dim.ai_comments || '暂无评语' }}</p>
                  <p class="detail-label" style="margin-top: 12px;">教师评语</p>
                  <p class="detail-text">{{ dim.final_comments || '暂无评语' }}</p>
                </div>
              </div>
            </div>

            <div class="comments-section">
              <div class="section-title">教师评语</div>
              <ElInput
                v-model="currentReport.final_comments"
                type="textarea"
                :rows="4"
                placeholder="输入教师评语..."
                class="comment-input"
              />
            </div>

            <div class="action-section">
              <ElButton 
                type="primary" 
                :loading="saving"
                class="save-btn"
                @click="saveScore"
              >
                <ElIcon :size="18">
                  <CircleCheck />
                </ElIcon>
                {{ currentReport.reviewed ? '更新评分' : '保存并审阅下一份' }}
              </ElButton>
              <div class="nav-buttons">
                <ElButton 
                  :disabled="isFirst" 
                  class="nav-btn"
                  @click="prevReport"
                >
                  <ElIcon :size="16">
                    <ArrowLeft />
                  </ElIcon>
                  上一份
                </ElButton>
                <ElButton 
                  :disabled="isLast" 
                  class="nav-btn"
                  @click="nextReport"
                >
                  下一份
                  <ElIcon :size="16">
                    <ArrowRight />
                  </ElIcon>
                </ElButton>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
    </div>
  </div>
</template>

<style scoped>
.review-page {
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 16px;
  gap: 16px;
}

.task-select-page {
  max-width: 800px;
  margin: 0 auto;
  width: 100%;
}

.task-select-header {
  text-align: center;
  padding: 32px;
  margin-bottom: 24px;
}

.task-select-title {
  font-size: 28px;
  font-weight: 700;
  color: #1e293b;
  margin: 0 0 8px 0;
}

.task-select-desc {
  font-size: 14px;
  color: #64748b;
  margin: 0;
}

.task-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.task-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px;
  cursor: pointer;
  transition: all 0.3s ease;
}

.task-card:hover:not(.disabled) {
  transform: translateY(-2px);
  box-shadow: 0 12px 40px rgba(99, 102, 241, 0.15);
}

.task-card.disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.task-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.task-name {
  font-size: 16px;
  font-weight: 600;
  color: #1e293b;
  margin: 0;
}

.task-course {
  font-size: 13px;
  color: #64748b;
  margin: 0;
}

.task-meta {
  display: flex;
  gap: 16px;
  margin-top: 8px;
}

.task-stat {
  font-size: 12px;
  color: #94a3b8;
}

.empty-state {
  padding: 60px 20px;
  text-align: center;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 16px;
}

.back-btn {
  padding: 10px 20px;
  border-radius: 12px;
}

.header-title {
  display: flex;
  flex-direction: column;
}

.page-title {
  font-size: 20px;
  font-weight: 600;
  color: #1e293b;
  margin: 0;
}

.page-subtitle {
  font-size: 12px;
  color: #64748b;
  margin: 4px 0 0;
}

.header-right {
  display: flex;
  gap: 12px;
}

.excel-actions {
  display: flex;
  gap: 8px;
}

.excel-btn {
  padding: 10px 16px;
  border-radius: 12px;
  font-size: 13px;
}

.upload-btn {
  background: rgba(59, 130, 246, 0.1);
  color: #3b82f6;
  border-color: rgba(59, 130, 246, 0.2);
}

.download-btn {
  background: #10b981;
  border-color: #10b981;
}

.refresh-btn {
  padding: 10px 20px;
  border-radius: 12px;
}

.workspace {
  flex: 1;
  display: grid;
  grid-template-columns: 320px 1fr 340px;
  gap: 16px;
  min-height: 0;
}

.left-panel, .center-panel, .right-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px;
  border-bottom: 1px solid rgba(0,0,0,0.04);
}

.panel-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
}

.panel-title {
  font-size: 15px;
  font-weight: 600;
  color: #1e293b;
  margin: 0;
}

.panel-count {
  font-size: 12px;
  color: #94a3b8;
}

.filter-section {
  padding: 12px;
  display: flex;
  gap: 8px;
  border-bottom: 1px solid rgba(0,0,0,0.04);
}

.search-box {
  flex: 1;
  display: flex;
  align-items: center;
  background: rgba(255, 255, 255, 0.7);
  border-radius: 10px;
  padding: 8px 12px;
  gap: 8px;
}

.search-input {
  flex: 1;
  background: transparent;
  border: none;
  outline: none;
  font-size: 13px;
  color: #1e293b;
}

.search-input::placeholder {
  color: #94a3b8;
}

.status-select {
  width: 100px;
}

.student-list {
  flex: 1;
  overflow: auto;
  padding: 12px;
}

.list-loading, .content-loading, .panel-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px;
}

.loading-spinner {
  width: 36px;
  height: 36px;
  border: 2px solid rgba(99, 102, 241, 0.1);
  border-top-color: #6366f1;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

.skeleton-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px;
  border-radius: 12px;
  margin-bottom: 8px;
  background: rgba(255, 255, 255, 0.5);
}

.skeleton-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: linear-gradient(90deg, #e2e8f0 25%, #f1f5f9 50%, #e2e8f0 75%);
  background-size: 200% 100%;
  animation: shimmer 1.5s ease-in-out infinite;
}

.skeleton-content {
  flex: 1;
  margin-left: 12px;
}

.skeleton-line {
  background: linear-gradient(90deg, #e2e8f0 25%, #f1f5f9 50%, #e2e8f0 75%);
  background-size: 200% 100%;
  animation: shimmer 1.5s ease-in-out infinite;
  border-radius: 4px;
  margin-bottom: 6px;
}

.skeleton-line-name {
  width: 60%;
  height: 14px;
}

.skeleton-line-report {
  width: 40%;
  height: 12px;
}

.skeleton-score {
  width: 40px;
  height: 24px;
  border-radius: 6px;
  background: linear-gradient(90deg, #e2e8f0 25%, #f1f5f9 50%, #e2e8f0 75%);
  background-size: 200% 100%;
  animation: shimmer 1.5s ease-in-out infinite;
}

@keyframes shimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}

.student-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px;
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.25s ease;
  margin-bottom: 8px;
  background: rgba(255, 255, 255, 0.5);
}

.student-item:hover {
  background: rgba(255, 255, 255, 0.8);
}

.student-item.active {
  background: rgba(99, 102, 241, 0.1);
  border: 1px solid rgba(99, 102, 241, 0.2);
}

.student-item.reviewed {
  opacity: 0.7;
}

.student-item.need-attention {
  border: 1px solid rgba(239, 68, 68, 0.3);
}

.student-avatar.need-attention {
  background: linear-gradient(135deg, #ef4444, #dc2626);
}

.status-tag {
  font-size: 11px;
  padding: 2px 8px;
}

.student-info {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1;
  min-width: 0;
}

.student-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 600;
  color: #ffffff;
  flex-shrink: 0;
}

.student-detail {
  flex: 1;
  min-width: 0;
}

.student-name {
  font-size: 14px;
  font-weight: 500;
  color: #1e293b;
  margin: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.student-report {
  font-size: 11px;
  color: #94a3b8;
  margin: 4px 0 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.student-score {
  display: flex;
  align-items: center;
  gap: 8px;
}

.score-value {
  font-size: 18px;
  font-weight: 700;
}

.report-content {
  flex: 1;
  overflow: auto;
  padding: 16px;
}

.content-empty {
  padding: 60px;
}

.report-body {
  height: 100%;
}

.report-meta {
  display: flex;
  gap: 32px;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid rgba(0,0,0,0.04);
}

.meta-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.meta-label {
  font-size: 11px;
  color: #94a3b8;
}

.meta-value {
  font-size: 14px;
  color: #1e293b;
  font-weight: 500;
}

.content-tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 20px;
}

.tab-item {
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 13px;
  color: #94a3b8;
  cursor: pointer;
  transition: all 0.2s ease;
}

.tab-item.active {
  background: rgba(59, 130, 246, 0.1);
  color: #3b82f6;
  font-weight: 500;
}

.content-text {
  font-size: 14px;
  color: #475569;
  line-height: 1.8;
}

.original-text {
  white-space: pre-wrap;
  word-wrap: break-word;
  font-family: 'Microsoft YaHei', 'PingFang SC', sans-serif;
  font-size: 13px;
  line-height: 1.8;
  color: #374151;
  margin: 0;
  padding: 16px;
  background: rgba(255, 255, 255, 0.6);
  border-radius: 12px;
  max-height: 600px;
  overflow-y: auto;
}

.preview-container {
  width: 100%;
  height: calc(100vh - 320px);
  min-height: 500px;
  border-radius: 12px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.8);
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
}

.preview-content {
  width: 100%;
  height: 100%;
  overflow-y: auto;
  padding: 16px;
  background: white;
  box-sizing: border-box;
}

.preview-content .docx-preview {
  display: block !important;
  visibility: visible !important;
  opacity: 1 !important;
}

.preview-content > div {
  display: block !important;
  visibility: visible !important;
  opacity: 1 !important;
  color: #374151 !important;
}

.preview-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #64748b;
}

.preview-error {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #ef4444;
}

.preview-content canvas {
  display: block;
  margin: 0 auto 16px;
  max-width: 100%;
  border-radius: 4px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.preview-content table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}

.preview-content th,
.preview-content td {
  border: 1px solid #e2e8f0;
  padding: 8px;
  text-align: left;
}

.preview-content th {
  background: #f1f5f9;
  font-weight: 600;
}

.preview-content tr:nth-child(even) {
  background: #f8fafc;
}

.docx-preview {
  font-family: 'Microsoft YaHei', 'PingFang SC', sans-serif;
  font-size: 14px;
  line-height: 1.8;
  color: #374151;
}

.no-summary {
  color: #94a3b8;
  font-style: italic;
}

.score-panel {
  flex: 1;
  overflow: auto;
  padding: 16px;
}

.panel-empty {
  padding: 40px;
}

.score-body {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.score-header {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 24px;
  padding: 20px;
  background: rgba(255, 255, 255, 0.5);
  border-radius: 16px;
}

.ai-score, .final-score {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.score-label {
  font-size: 12px;
  color: #94a3b8;
  margin: 0;
}

.score-number {
  font-size: 40px;
  font-weight: 700;
  margin: 0;
  line-height: 1;
}

.score-status {
  font-size: 12px;
  color: #94a3b8;
}

.score-divider {
  width: 1px;
  height: 60px;
  background: rgba(0,0,0,0.08);
}

.score-diff {
  font-size: 13px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 4px;
}

.score-diff.up {
  color: #10b981;
}

.score-diff.down {
  color: #ef4444;
}

.score-diff.same {
  color: #94a3b8;
}

.slider-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.slider-label {
  font-size: 13px;
  color: #64748b;
  font-weight: 500;
}

.quick-score-buttons {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.quick-btn {
  padding: 6px 14px;
  border: 1px solid rgba(0,0,0,0.08);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.7);
  color: #475569;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.quick-btn:hover {
  border-color: rgba(99, 102, 241, 0.3);
  background: rgba(99, 102, 241, 0.08);
}

.quick-btn.active {
  border-color: #6366f1;
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
  font-weight: 600;
}

.custom-slider {
  width: 100%;
}

.dimensions-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-title {
  font-size: 13px;
  color: #64748b;
  font-weight: 500;
}

.dimension-card {
  background: rgba(255, 255, 255, 0.5);
  border-radius: 12px;
  overflow: hidden;
  transition: all 0.25s ease;
}

.dimension-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px;
  cursor: pointer;
}

.dimension-header:hover {
  background: rgba(255, 255, 255, 0.7);
}

.dimension-info {
  display: flex;
  align-items: center;
  gap: 12px;
}

.dimension-name {
  font-size: 14px;
  color: #1e293b;
  font-weight: 500;
}

.dimension-weight {
  font-size: 12px;
  color: #a855f7;
  background: rgba(168, 85, 247, 0.1);
  padding: 2px 8px;
  border-radius: 6px;
}

.dimension-score .score-value {
  font-size: 18px;
}

.dimension-detail {
  padding: 0 14px 14px;
}

.detail-label {
  font-size: 11px;
  color: #94a3b8;
  margin: 0 0 8px;
}

.detail-text {
  font-size: 13px;
  color: #475569;
  line-height: 1.6;
  margin: 0;
  padding: 12px;
  background: rgba(255, 255, 255, 0.7);
  border-radius: 8px;
}

.comments-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.comment-input {
  width: 100%;
}

.action-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: auto;
}

.save-btn {
  width: 100%;
  padding: 14px;
  border-radius: 14px;
  font-weight: 600;
  font-size: 15px;
}

.nav-buttons {
  display: flex;
  gap: 12px;
}

.nav-btn {
  flex: 1;
  padding: 12px;
  border-radius: 12px;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

:deep(.el-empty__description) {
  color: #94a3b8;
}

:deep(.el-slider__runway) {
  background: rgba(0,0,0,0.06);
}

:deep(.el-slider__bar) {
  background: linear-gradient(90deg, #6366f1, #8b5cf6);
}

:deep(.el-slider__thumb) {
  background: #ffffff;
  border-color: #6366f1;
}
</style>
