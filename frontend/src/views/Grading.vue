<script setup>
import { ref, computed, onMounted } from 'vue';
import { useRouter, useRoute } from 'vue-router';
import { ElButton, ElUpload, ElMessage, ElInput, ElProgress, ElIcon, ElSelect, ElOption, ElCheckbox } from 'element-plus';
import { Upload, CircleCheck, ArrowRight, ArrowLeft, Plus, Delete } from '@element-plus/icons-vue';
import { request } from '../utils/request';

const router = useRouter();
const route = useRoute();
const currentStep = ref(0);
const rubricFile = ref(null);
const reportFile = ref(null);
const teacherExcelFile = ref(null);
const hasTeacherExcel = ref(false);
const taskId = ref('');
const rubric = ref(null);
const dimensions = ref([]);

onMounted(() => {
  const routeTaskId = route.params.taskId;
  if (routeTaskId) {
    taskId.value = routeTaskId;
    loadTaskData(routeTaskId);
  }
});

const loadTaskData = async (taskId) => {
  try {
    const res = await request.get(`/api/task/${taskId}`);
    const task = res;
    if (task.status === 'rubric_confirmed') {
      currentStep.value = 1;
    } else if (task.status === 'reports_uploaded' || task.status === 'processing') {
      currentStep.value = 2;
      reportCount.value = task.total_reports || 0;
      progress.value = task.total_reports ? Math.round((task.scored_count || 0) / task.total_reports * 100) : 0;
      if (task.status === 'processing') {
        scoringStatus.value = 'running';
        startPollingFallback();
      }
    }
  } catch (e) {
    console.error('加载任务数据失败', e);
  }
};
const scoringStatus = ref('idle');
const progress = ref(0);
const reportCount = ref(0);
const isSubmitting = ref(false);
const parseStatus = ref('idle');
const currentStepMessage = ref('');
const currentReportName = ref('');
const completedReports = ref(0);
const parseMessage = ref('');
const reportType = ref('project_report');

const reportTypes = [
  { value: 'project_report', label: '项目报告' },
  { value: 'experiment_report', label: '实验报告' },
  { value: 'course_paper', label: '课程论文' },
  { value: 'other', label: '其他' }
];

const steps = [
  { title: '上传评分细则', desc: '定义评分标准' },
  { title: '上传报告归档', desc: '学生作业包' },
  { title: 'AI智能评分', desc: '自动评分中' }
];

const canProceed = computed(() => {
  if (currentStep.value === 0) return rubricFile.value !== null && rubric.value !== null && dimensions.value.length > 0;
  if (currentStep.value === 1) return reportUploaded.value === true && reportCount.value > 0;
  return false;
});

const totalWeight = computed(() => {
  return dimensions.value.reduce((sum, dim) => sum + (Number(dim.weight) || 0), 0);
});

const handleRubricUpload = async (file) => {
  rubricFile.value = file;
  parseStatus.value = 'running';
  parseMessage.value = '正在解析评分细则...';
  rubric.value = null;
  
  try {
    const formData = new FormData();
    const fileObj = file.raw || file;
    formData.append('file', fileObj);
    formData.append('report_type', reportType.value);
    
    const res = await request.post('/api/upload-rubric', formData);
    taskId.value = res.task_id;
    rubric.value = res.rubric;
    
    if (rubric.value && rubric.value.dimensions) {
      dimensions.value = rubric.value.dimensions.map(d => ({
        name: d.name,
        weight: d.weight || 100 / rubric.value.dimensions.length,
        criteria: d.criteria || '',
        ai_comments: d.ai_comments || ''
      }));
      parseStatus.value = 'success';
      parseMessage.value = `解析成功，识别到 ${dimensions.value.length} 个评分维度`;
    } else {
      parseStatus.value = 'error';
      parseMessage.value = '未识别到评分维度，请检查文件内容';
    }
  } catch (e) {
    parseStatus.value = 'error';
    parseMessage.value = '解析失败，请重试';
    console.error('解析失败', e);
  }
  
  return false;
};

const reportUploaded = ref(false);

const handleReportUpload = async (file) => {
  reportFile.value = file;
  reportUploaded.value = false;
  
  try {
    const formData = new FormData();
    const fileObj = file.raw || file;
    formData.append('file', fileObj);
    
    if (hasTeacherExcel.value && teacherExcelFile.value) {
      const excelObj = teacherExcelFile.value.raw || teacherExcelFile.value;
      formData.append('teacher_excel', excelObj);
    }
    
    const res = await request.post(`/api/upload-reports/${taskId.value}`, formData);
    reportCount.value = res.total;
    reportUploaded.value = true;
    ElMessage.success(`上传成功，共 ${res.total} 份报告`);
  } catch (e) {
    ElMessage.error('报告上传失败，请重试');
    console.error('上传失败', e);
  }
  
  return false;
};

const handleTeacherExcelUpload = async (file) => {
  teacherExcelFile.value = file;
  return false;
};

const updateDimension = (index, field, value) => {
  if (field === 'weight') {
    dimensions.value[index].weight = Math.min(100, Math.max(1, Number(value) || 0));
  } else {
    dimensions.value[index][field] = value;
  }
};

const addDimension = () => {
  const remaining = 100 - totalWeight.value;
  dimensions.value.push({
    name: `维度 ${dimensions.value.length + 1}`,
    weight: remaining > 0 ? remaining : 10,
    criteria: '',
    ai_comments: ''
  });
};

const removeDimension = (index) => {
  if (dimensions.value.length > 1) {
    dimensions.value.splice(index, 1);
  }
};

const nextStep = async () => {
  if (!canProceed.value) {
    const messages = ['请先上传评分细则并等待解析完成', '请先上传报告归档'];
    ElMessage.warning(messages[currentStep.value]);
    return;
  }
  
  isSubmitting.value = true;
  
  try {
    if (currentStep.value === 0) {
      const confirmedRubric = {
        ...rubric.value,
        dimensions: dimensions.value
      };
      
      await request.post(`/api/confirm-rubric/${taskId.value}`, confirmedRubric);
      ElMessage.success('维度已确认');
      currentStep.value++;
    } else if (currentStep.value === 1) {
      currentStep.value++;
      await startScoring();
    }
  } catch (e) {
    const messages = ['确认失败', '上传失败'];
    ElMessage.error(messages[currentStep.value]);
  } finally {
    isSubmitting.value = false;
  }
};

const prevStep = () => {
  if (currentStep.value > 0) currentStep.value--;
};

const startScoring = async () => {
  scoringStatus.value = 'running';
  progress.value = 0;
  
  try {
    const token = localStorage.getItem('token');
    const url = `${window.location.protocol}//${window.location.host}/api/start-scoring-stream/${taskId.value}`;
    
    const response = await fetch(url, {
      headers: {
        'Authorization': `Bearer ${token}`
      }
    });
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    
    while (true) {
      const { done, value } = await reader.read();
      
      if (done) {
        break;
      }
      
      buffer += decoder.decode(value, { stream: true });
      
      const ssePattern = /data:\s*(\{[\s\S]*?\})\s*\n?/g;
      let match;
      let lastIndex = 0;
      while ((match = ssePattern.exec(buffer)) !== null) {
        try {
          const dataStr = match[1];
          const cleanedStr = dataStr.replace(/^```(?:json)?\s*|\s*```$/g, '').trim();
          const data = JSON.parse(cleanedStr);
          console.log('SSE event received:', data);
          
          if (data.type === 'progress') {
            progress.value = data.percentage;
            completedReports.value = data.completed || 0;
            if (data.message) {
              currentStepMessage.value = data.message;
            }
            if (data.filename) {
              currentReportName.value = data.filename;
            }
          } else if (data.type === 'step') {
            currentStepMessage.value = data.message || '处理中...';
            if (data.filename) {
              currentReportName.value = data.filename;
            }
            if (data.completed_count !== undefined && data.total_reports) {
              completedReports.value = data.completed_count;
              progress.value = Math.round(data.completed_count / data.total_reports * 100);
            }
          } else if (data.type === 'step_complete') {
            currentStepMessage.value = data.message || '步骤完成';
          } else if (data.type === 'done') {
            if (data.status === 'completed') {
              progress.value = 100;
              completedReports.value = reportCount.value;
              currentStepMessage.value = '评分完成';
              scoringStatus.value = 'success';
              ElMessage.success('评分完成');
              setTimeout(() => router.push(`/app/review/${taskId.value}`), 1500);
            } else {
              scoringStatus.value = 'error';
              ElMessage.error('评分失败');
            }
            return;
          }
        } catch (e) {
          console.error('解析 SSE 消息失败:', e);
        }
        lastIndex = match.index + match[0].length;
      }
      buffer = buffer.substring(lastIndex);
    }
    
  } catch (e) {
    console.error('SSE 连接错误', e);
    scoringStatus.value = 'error';
    startPollingFallback();
  }
};

const startPollingFallback = () => {
  const checkInterval = setInterval(async () => {
    try {
      const res = await request.get(`/api/task/${taskId.value}`);
      const task = res;
      
      if (task.status === 'completed') {
        clearInterval(checkInterval);
        progress.value = 100;
        scoringStatus.value = 'success';
        ElMessage.success('评分完成');
        setTimeout(() => router.push(`/app/review/${taskId.value}`), 1000);
      } else if (task.status === 'failed') {
        clearInterval(checkInterval);
        scoringStatus.value = 'error';
        ElMessage.error('评分失败');
      } else {
        if (task.total_reports && task.scored_count !== undefined) {
          progress.value = Math.round((task.scored_count / task.total_reports) * 100);
          completedReports.value = task.scored_count;
          currentStepMessage.value = `已完成 ${task.scored_count}/${task.total_reports} 份报告`;
        }
      }
    } catch (e) {
      console.error('轮询失败', e);
    }
  }, 2000);
};
</script>

<template>
  <div class="grading">
    <div class="steps">
      <div
        v-for="(step, index) in steps"
        :key="index"
        class="step"
        :class="{
          active: index === currentStep,
          done: index < currentStep
        }"
      >
        <div class="step-dot">
            <ElIcon v-if="index < currentStep" :size="14">
              <CircleCheck />
            </ElIcon>
            <span v-else>{{ index + 1 }}</span>
          </div>
        <div class="step-line" v-if="index < steps.length - 1"></div>
        <span class="step-label">{{ step.title }}</span>
      </div>
    </div>

    <div class="card glass-card">
      <div class="card-body">
        <div v-if="currentStep === 0" class="step-content">
          <div class="section-title">{{ steps[currentStep].title }}</div>
          <div class="section-desc">{{ steps[currentStep].desc }}</div>

          <div class="report-type-selector">
            <span class="selector-label">报告类型</span>
            <ElSelect v-model="reportType" class="type-select" placeholder="请选择报告类型">
              <ElOption 
                v-for="type in reportTypes" 
                :key="type.value" 
                :label="type.label" 
                :value="type.value" 
              />
            </ElSelect>
          </div>

          <div class="upload-box">
            <ElUpload :show-file-list="false" :accept="'.xlsx,.xls,.docx,.doc,.pdf'" :before-upload="handleRubricUpload">
              <div :class="['upload-area', { filled: rubricFile }]">
                <ElIcon :size="24" :color="rubricFile ? '#6366f1' : '#64748b'">
                  <Upload />
                </ElIcon>
                <span>{{ rubricFile ? rubricFile.name : '点击上传评分细则' }}</span>
                <span class="hint">Word、Excel、PDF</span>
              </div>
            </ElUpload>
          </div>

          <div v-if="parseStatus === 'running'" class="parse-status running">
            <div class="parse-spinner"></div>
            <span>{{ parseMessage }}</span>
          </div>

          <div v-else-if="parseStatus === 'success'" class="parse-status success">
            <ElIcon :size="16" color="#10b981">
              <CircleCheck />
            </ElIcon>
            <span>{{ parseMessage }}</span>
          </div>

          <div v-else-if="parseStatus === 'error'" class="parse-status error">
            <span>{{ parseMessage }}</span>
          </div>

          <div v-if="dimensions.length" class="dimensions-panel">
            <div class="panel-header">
              <span class="panel-title">评分维度（可编辑）</span>
              <span :class="['weight-total', { warning: totalWeight !== 100 }]">
                {{ totalWeight }}%
              </span>
            </div>
            
            <div class="dimensions-list">
              <div
                v-for="(dim, index) in dimensions"
                :key="index"
                class="dimension-row"
              >
                <div class="dim-index">{{ index + 1 }}</div>
                <div class="dim-name-cell">
                  <ElInput
                    v-model="dim.name"
                    placeholder="维度名称"
                    size="small"
                    class="name-input"
                    @input="updateDimension(index, 'name', dim.name)"
                  />
                </div>
                <div class="dim-weight-cell">
                  <ElInput
                    v-model.number="dim.weight"
                    type="number"
                    placeholder="%"
                    size="small"
                    class="weight-input"
                    min="1"
                    max="100"
                    @input="updateDimension(index, 'weight', dim.weight)"
                  />
                </div>
                <button 
                  class="delete-btn" 
                  @click="removeDimension(index)"
                  :disabled="dimensions.length <= 1"
                >
                  <ElIcon :size="14">
                    <Delete />
                  </ElIcon>
                </button>
              </div>
            </div>
            
            <button class="add-dim-btn" @click="addDimension">
              <ElIcon :size="14">
                <Plus />
              </ElIcon>
              添加维度
            </button>
          </div>
        </div>

        <div v-else-if="currentStep === 1" class="step-content">
          <div class="section-title">{{ steps[currentStep].title }}</div>
          <div class="section-desc">{{ steps[currentStep].desc }}</div>

          <div class="upload-box">
            <ElUpload :show-file-list="false" :accept="'.zip,.rar,.7z'" :before-upload="handleReportUpload">
              <div :class="['upload-area', { filled: reportFile }]">
                <ElIcon :size="24" :color="reportFile ? '#10b981' : '#64748b'">
                  <Upload />
                </ElIcon>
                <span>{{ reportFile ? reportFile.name : '点击上传报告归档' }}</span>
                <span class="hint">ZIP、RAR、7Z</span>
              </div>
            </ElUpload>
          </div>

          <div v-if="reportFile" class="file-info">
            <div class="info-row">
              <span>文件名</span>
              <span class="value">{{ reportFile.name }}</span>
            </div>
            <div class="info-row">
              <span>大小</span>
              <span class="value">{{ (reportFile.size / 1024 / 1024).toFixed(2) }} MB</span>
            </div>
          </div>

          <div class="excel-option">
            <ElCheckbox v-model="hasTeacherExcel" class="excel-checkbox">
              我有自带的成绩表模板
            </ElCheckbox>
            <div v-if="hasTeacherExcel" class="excel-upload">
              <ElUpload 
                :show-file-list="false" 
                :accept="'.xlsx,.xls'" 
                :before-upload="handleTeacherExcelUpload"
              >
                <div :class="['upload-area small', { filled: teacherExcelFile }]">
                  <ElIcon :size="20" :color="teacherExcelFile ? '#3b82f6' : '#64748b'">
                    <Upload />
                  </ElIcon>
                  <span>{{ teacherExcelFile ? teacherExcelFile.name : '点击上传成绩表模板' }}</span>
                  <span class="hint">XLSX、XLS</span>
                </div>
              </ElUpload>
            </div>
          </div>

          <div v-if="dimensions.length" class="summary-panel">
            <div class="summary-title">评分维度预览</div>
            <div class="dimensions-preview">
              <span v-for="dim in dimensions" :key="dim.name" class="dim-tag">
                {{ dim.name }} {{ dim.weight }}%
              </span>
            </div>
          </div>
        </div>

        <div v-else-if="currentStep === 2" class="step-content scoring-step">
          <div v-if="scoringStatus === 'running'" class="scoring-running">
            <div class="spinner">
              <div class="spinner-ring"></div>
              <span>{{ progress }}%</span>
            </div>
            <p class="report-info">{{ completedReports }}/{{ reportCount }} 份报告</p>
            <p class="step-message">{{ currentReportName ? currentReportName + ' - ' : '' }}{{ currentStepMessage || '正在评分中...' }}</p>
            <ElProgress :percentage="progress" :stroke-width="4" />
          </div>

          <div v-else-if="scoringStatus === 'success'" class="scoring-done">
            <ElIcon :size="40" color="#10b981">
              <CircleCheck />
            </ElIcon>
            <p>评分完成，正在跳转...</p>
          </div>

          <div v-else-if="scoringStatus === 'error'" class="scoring-error">
            <p>评分失败，请检查后端服务或查看日志</p>
            <ElButton @click="prevStep">返回重试</ElButton>
          </div>
        </div>
      </div>

      <div class="card-footer">
        <ElButton v-if="currentStep > 0" plain @click="prevStep" :disabled="isSubmitting" size="small">
          <ArrowLeft :size="14" />
          上一步
        </ElButton>
        <ElButton
          v-if="currentStep < 2"
          type="primary"
          :disabled="!canProceed || isSubmitting"
          @click="nextStep"
          :loading="isSubmitting"
          size="small"
        >
          {{ currentStep === 1 ? '上传并评分' : '下一步' }}
          <ArrowRight :size="14" />
        </ElButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.grading {
  max-width: none;
  margin: 0;
  display: flex;
  flex-direction: column;
  height: calc(100vh - 110px);
  padding: 12px;
  gap: 12px;
}

.steps {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 24px;
  padding: 8px 0;
}

.step {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  position: relative;
}

.step-dot {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #f1f5f9;
  border: 2px solid #cbd5e1;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  color: #94a3b8;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}

.step.active .step-dot {
  background: #6366f1;
  border-color: #6366f1;
  color: white;
  box-shadow: 0 4px 12px rgba(99, 102, 241, 0.4);
}

.step.done .step-dot {
  background: #10b981;
  border-color: #10b981;
  color: white;
  box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3);
}

.step-line {
  position: absolute;
  top: 12px;
  left: calc(50% + 12px);
  right: -50%;
  width: 48px;
  height: 2px;
  background: #e2e8f0;
}

.step.done .step-line {
  background: #10b981;
}

.step-label {
  font-size: 11px;
  color: #94a3b8;
  white-space: nowrap;
}

.step.active .step-label {
  color: #6366f1;
  font-weight: 500;
}

.card {
  flex: 1;
  display: flex;
  flex-direction: column;
  padding: 16px;
  min-height: 0;
  border-radius: 16px;
}

.card-body {
  flex: 1;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.step-content {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.section-title {
  font-size: 18px;
  font-weight: 600;
  color: #1e293b;
  margin: 0;
}

.section-desc {
  font-size: 13px;
  color: #64748b;
  margin: 0;
}

.upload-box {
  width: 100%;
}

.upload-area {
  border: 2px dashed #cbd5e1;
  border-radius: 12px;
  padding: 20px;
  text-align: center;
  cursor: pointer;
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
  background: rgba(255, 255, 255, 0.5);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.upload-area:hover {
  border-color: #6366f1;
  background: rgba(99, 102, 241, 0.05);
}

.upload-area.filled {
  border-color: #6366f1;
  background: rgba(99, 102, 241, 0.08);
}

.upload-area span {
  font-size: 14px;
  color: #1e293b;
  font-weight: 500;
}

.upload-area .hint {
  font-size: 12px;
  color: #94a3b8;
}

.upload-area.small {
  padding: 12px 16px;
}

.upload-area.small span {
  font-size: 13px;
}

.excel-option {
  margin-top: 16px;
}

.excel-checkbox {
  font-size: 13px;
  color: #475569;
  margin-bottom: 10px;
}

.excel-upload {
  padding-top: 8px;
}

.parse-status {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
}

.parse-status.running {
  background: rgba(99, 102, 241, 0.08);
  color: #6366f1;
}

.parse-status.success {
  background: rgba(16, 185, 129, 0.06);
  color: #10b981;
}

.parse-status.error {
  background: rgba(239, 68, 68, 0.06);
  color: #ef4444;
}

.parse-spinner {
  width: 16px;
  height: 16px;
  border: 2px solid rgba(99, 102, 241, 0.2);
  border-top-color: #6366f1;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

.dimensions-panel {
  background: rgba(255, 255, 255, 0.6);
  border-radius: 12px;
  padding: 14px;
  border: 1px solid rgba(0,0,0,0.04);
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.panel-title {
  font-size: 13px;
  font-weight: 600;
  color: #1e293b;
}

.weight-total {
  font-size: 12px;
  color: #10b981;
  font-weight: 600;
  padding: 3px 10px;
  background: rgba(16, 185, 129, 0.1);
  border-radius: 6px;
}

.weight-total.warning {
  color: #f59e0b;
  background: rgba(245, 158, 11, 0.1);
}

.dimensions-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.dimension-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px;
  background: rgba(255, 255, 255, 0.8);
  border-radius: 8px;
}

.dim-index {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
  font-size: 11px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.dim-name-cell {
  flex: 1;
  min-width: 0;
}

.name-input {
  width: 100%;
}

.dim-weight-cell {
  width: 80px;
}

.weight-input {
  width: 100%;
}

.delete-btn {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  border: none;
  background: rgba(239, 68, 68, 0.08);
  color: #ef4444;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.delete-btn:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.15);
}

.delete-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.add-dim-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  padding: 10px;
  margin-top: 10px;
  border-radius: 8px;
  border: 1px dashed #cbd5e1;
  background: rgba(255, 255, 255, 0.5);
  color: #64748b;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.add-dim-btn:hover {
  border-color: #6366f1;
  color: #6366f1;
  background: rgba(99, 102, 241, 0.05);
}

.file-info {
  padding: 12px;
  background: rgba(16, 185, 129, 0.06);
  border-radius: 10px;
  border: 1px solid rgba(16, 185, 129, 0.15);
}

.info-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 0;
  font-size: 13px;
  color: #64748b;
}

.info-row .value {
  color: #1e293b;
  font-weight: 500;
}

.summary-panel {
  background: rgba(255, 255, 255, 0.6);
  border-radius: 12px;
  padding: 14px;
  border: 1px solid rgba(0,0,0,0.04);
}

.summary-title {
  font-size: 12px;
  color: #64748b;
  margin-bottom: 10px;
}

.dimensions-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.dim-tag {
  padding: 5px 10px;
  background: rgba(255, 255, 255, 0.8);
  border-radius: 6px;
  font-size: 12px;
  color: #475569;
  border: 1px solid rgba(0,0,0,0.04);
}

.scoring-step {
  align-items: center;
  justify-content: center;
  text-align: center;
}

.scoring-running {
  width: 100%;
}

.spinner {
  width: 64px;
  height: 64px;
  margin: 0 auto 16px;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 700;
  color: #6366f1;
}

.spinner-ring {
  position: absolute;
  inset: 0;
  border-radius: 50%;
  border: 3px solid #e2e8f0;
  border-top-color: #6366f1;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.scoring-running p {
  font-size: 14px;
  color: #64748b;
  margin: 0 0 16px;
}

.scoring-done {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.scoring-done p {
  font-size: 14px;
  color: #64748b;
  margin: 0;
}

.scoring-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  padding: 16px;
}

.scoring-error p {
  font-size: 14px;
  color: #ef4444;
  margin: 0;
}

.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 12px;
  margin-top: 12px;
  border-top: 1px solid rgba(0,0,0,0.04);
}
</style>
