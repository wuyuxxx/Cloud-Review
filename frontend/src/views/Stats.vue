<script setup>import { ref, onMounted, computed } from 'vue';
import { useRoute } from 'vue-router';
import { ElCard, ElRow, ElCol, ElTable, ElTableColumn, ElProgress, ElTag, ElButton, ElIcon, ElTooltip } from 'element-plus';
import { Download, TrendCharts, User, Trophy, Histogram, Document } from '@element-plus/icons-vue';
import { request } from '../utils/request';
const route = useRoute();
const taskId = ref(route.params.taskId || '1');
const stats = ref({
 total_students: 0,
 avg_score: 0,
 max_score: 0,
 min_score: 0,
 median_score: 0,
 std_dev: 0,
 pass_rate: 0,
 excellent_rate: 0,
 good_rate: 0
});
const scoreDistribution = ref([]);
const scoreList = ref([]);
const loading = ref(false);
const loadStats = async () => {
 loading.value = true;
 try {
 const res = await request.get(`/api/reports/${taskId.value}`);
 const scores = res || [];
 scoreList.value = scores.map((s, i) => ({ ...s, rank: i + 1 }));
 if (scores.length > 0) {
 const scoreValues = scores.map(s => s.score).sort((a, b) => a - b);
 const len = scoreValues.length;
 stats.value = {
 total_students: len,
 avg_score: Math.round(scoreValues.reduce((a, b) => a + b, 0) / len * 10) / 10,
 max_score: scoreValues[len - 1],
 min_score: scoreValues[0],
 median_score: len % 2 === 0
 ? Math.round((scoreValues[len / 2 - 1] + scoreValues[len / 2]) / 2 * 10) / 10
 : scoreValues[Math.floor(len / 2)],
 std_dev: Math.round(Math.sqrt(scoreValues.reduce((sum, val) => sum + Math.pow(val - stats.value.avg_score, 2), 0) / len) * 10) / 10,
 pass_rate: Math.round(scores.filter(s => s.score >= 60).length / len * 100),
 excellent_rate: Math.round(scores.filter(s => s.score >= 90).length / len * 100),
 good_rate: Math.round(scores.filter(s => s.score >= 80 && s.score < 90).length / len * 100)
 };
 const dist = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
 scoreValues.forEach(score => {
 const idx = Math.min(Math.floor(score / 10), 9);
 dist[idx]++;
 });
 scoreDistribution.value = dist;
 }
 }
 catch (e) {
 stats.value = {
 total_students: 45,
 avg_score: 82.5,
 max_score: 98,
 min_score: 62,
 median_score: 84,
 std_dev: 8.3,
 pass_rate: 100,
 excellent_rate: 11,
 good_rate: 33
 };
 scoreDistribution.value = [0, 0, 0, 1, 3, 8, 12, 15, 4, 2];
 scoreList.value = [
 { student_id: 'S001', name: '张三', score: 86, rank: 12 },
 { student_id: 'S002', name: '李四', score: 78, rank: 25 },
 { student_id: 'S003', name: '王五', score: 98, rank: 1 },
 { student_id: 'S004', name: '赵六', score: 85, rank: 14 },
 { student_id: 'S005', name: '钱七', score: 72, rank: 32 },
 { student_id: 'S006', name: '孙八', score: 91, rank: 5 },
 { student_id: 'S007', name: '周九', score: 88, rank: 8 },
 { student_id: 'S008', name: '吴十', score: 82, rank: 18 }
 ];
 } finally {
 loading.value = false;
 }
};
const getScoreColor = (score) => {
 if (score >= 90)
 return '#10b981';
 if (score >= 80)
 return '#3b82f6';
 if (score >= 70)
 return '#f59e0b';
 if (score >= 60)
 return '#f97316';
 return '#ef4444';
};
const getScoreLevel = (score) => {
 if (score >= 90)
 return { text: '优秀', color: '#10b981' };
 if (score >= 80)
 return { text: '良好', color: '#3b82f6' };
 if (score >= 70)
 return { text: '中等', color: '#f59e0b' };
 if (score >= 60)
 return { text: '及格', color: '#f97316' };
 return { text: '不及格', color: '#ef4444' };
};
const getRankTag = (rank) => {
 if (rank === 1)
 return { text: '🥇', type: 'success' };
 if (rank === 2)
 return { text: '🥈', type: 'primary' };
 if (rank === 3)
 return { text: '🥉', type: 'warning' };
 return null;
};
const getPieStyle = () => {
 const data = pieData.value;
 let gradient = '';
 let current = 0;
 data.forEach(item => {
 gradient += `${item.color} ${current}% ${current + item.value}%,`;
 current += item.value;
 });
 return { background: `conic-gradient(${gradient.slice(0, -1)})` };
};
const pieData = computed(() => {
 const total = scoreDistribution.value.reduce((a, b) => a + b, 0) || 1;
 return [
 { label: '优秀', value: stats.value.excellent_rate, color: '#10b981' },
 { label: '良好', value: stats.value.good_rate, color: '#3b82f6' },
 { label: '中等', value: Math.round((scoreDistribution.value[6] + scoreDistribution.value[5]) / total * 100), color: '#f59e0b' },
 { label: '及格', value: Math.round(scoreDistribution.value[4] / total * 100), color: '#f97316' },
 { label: '不及格', value: 100 - stats.value.pass_rate, color: '#ef4444' }
 ];
});
const exportExcel = async () => {
 try {
 const res = await request.get(`/api/download/${taskId.value}`, { responseType: 'blob' });
 const blob = new Blob([res.data], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
 const url = window.URL.createObjectURL(blob);
 const a = document.createElement('a');
 a.href = url;
 a.download = `成绩统计_${taskId.value}.xlsx`;
 document.body.appendChild(a);
 a.click();
 document.body.removeChild(a);
 window.URL.revokeObjectURL(url);
 } catch (e) {
 console.error('导出失败', e);
 }
};
onMounted(() => {
 loadStats();
});
</script>

<template>
  <div class="stats-page">
    <div class="page-header">
      <div>
        <h2>成绩统计</h2>
        <p>任务 ID: {{ taskId }}</p>
      </div>
      <ElButton @click="exportExcel" class="export-btn">
        <ElIcon><Document /></ElIcon>
        导出成绩
      </ElButton>
    </div>

    <ElRow :gutter="16" class="stats-grid">
      <ElCol :span="6" v-for="item in [
        { label: '总人数', value: stats.total_students, icon: User, color: '#6366f1', bg: 'bg-indigo' },
        { label: '平均分', value: stats.avg_score, icon: Histogram, color: '#10b981', bg: 'bg-emerald' },
        { label: '最高分', value: stats.max_score, icon: Trophy, color: '#f59e0b', bg: 'bg-amber' },
        { label: '最低分', value: stats.min_score, icon: User, color: '#8b5cf6', bg: 'bg-violet' },
        { label: '中位数', value: stats.median_score, icon: Histogram, color: '#06b6d4', bg: 'bg-cyan' },
        { label: '标准差', value: stats.std_dev, icon: TrendCharts, color: '#ec4899', bg: 'bg-pink' },
        { label: '及格率', value: stats.pass_rate + '%', icon: Histogram, color: '#10b981', bg: 'bg-green' },
        { label: '优秀率', value: stats.excellent_rate + '%', icon: Trophy, color: '#f59e0b', bg: 'bg-yellow' }
      ]" :key="item.label">
        <ElCard class="stat-card" shadow="hover">
          <div class="stat-content">
            <div>
              <p class="stat-label">{{ item.label }}</p>
              <p class="stat-value" :style="{ color: item.color }">{{ item.value }}</p>
            </div>
            <div class="stat-icon" :class="item.bg">
              <ElIcon :size="20" color="#fff">
                <component :is="item.icon" />
              </ElIcon>
            </div>
          </div>
        </ElCard>
      </ElCol>
    </ElRow>

    <ElRow :gutter="16" class="charts-row">
      <ElCol :span="12">
        <ElCard class="chart-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <span class="card-title">分数分布</span>
              <span class="card-subtitle">标准差: {{ stats.std_dev }}</span>
            </div>
          </template>
          <div class="bar-chart">
            <div v-for="(count, index) in scoreDistribution" :key="index" class="bar-item">
              <div class="bar-wrapper">
                <div
                  class="bar"
                  :style="{
                    height: scoreDistribution.length ? (count / Math.max(...scoreDistribution) * 150) + 'px' : '0px',
                    background: index >= 6 ? '#10b981' : index >= 4 ? '#3b82f6' : index >= 2 ? '#f59e0b' : '#ef4444'
                  }"
                ></div>
                <span v-if="count > 0" class="bar-count">{{ count }}</span>
              </div>
              <span class="bar-label">{{ index * 10 }}-{{ (index + 1) * 10 }}</span>
            </div>
          </div>
        </ElCard>
      </ElCol>
      <ElCol :span="12">
        <ElCard class="chart-card" shadow="hover">
          <template #header>
            <div class="card-header">
              <span class="card-title">等级占比</span>
            </div>
          </template>
          <div class="pie-chart">
            <div class="pie-container">
              <div class="pie" :style="getPieStyle()"></div>
              <div class="pie-center">
                <span class="pie-total">{{ stats.total_students }}</span>
                <span class="pie-label">总人数</span>
              </div>
            </div>
            <div class="pie-legend">
              <div v-for="item in pieData" :key="item.label" class="legend-item">
                <span class="legend-dot" :style="{ background: item.color }"></span>
                <span class="legend-label">{{ item.label }}</span>
                <span class="legend-value">{{ item.value }}%</span>
              </div>
            </div>
          </div>
        </ElCard>
      </ElCol>
    </ElRow>

    <ElCard class="table-card" shadow="hover">
      <template #header>
        <div class="card-header">
          <span class="card-title">分数列表</span>
          <span class="card-subtitle">共 {{ scoreList.length }} 人</span>
        </div>
      </template>
      <ElTable :data="scoreList" class="score-table" stripe>
        <ElTableColumn prop="rank" label="排名" width="70" align="center">
          <template #default="{ row }">
            <ElTag v-if="getRankTag(row.rank)" :type="getRankTag(row.rank).type" size="small" class="rank-tag">
              {{ getRankTag(row.rank).text }}
            </ElTag>
            <span v-else class="rank-text">第{{ row.rank }}名</span>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="name" label="姓名" width="100" />
        <ElTableColumn prop="student_id" label="学号" width="120" />
        <ElTableColumn prop="score" label="分数" width="100" align="center">
          <template #default="{ row }">
            <span class="score-value" :style="{ color: getScoreColor(row.score) }">
              {{ row.score }}
            </span>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="score" label="等级" width="90" align="center">
          <template #default="{ row }">
            <ElTag :style="{ background: getScoreLevel(row.score).color + '15', color: getScoreLevel(row.score).color }" size="small">
              {{ getScoreLevel(row.score).text }}
            </ElTag>
          </template>
        </ElTableColumn>
      </ElTable>
    </ElCard>
  </div>
</template>

<style scoped>
.stats-page {
  padding: 30px;
  height: 100%;
  overflow: auto;
  background: linear-gradient(135deg, rgba(240, 249, 255, 0.9), rgba(253, 242, 248, 0.9));
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 30px;
}

.page-header h2 {
  font-size: 24px;
  font-weight: 600;
  color: #1e293b;
  margin: 0;
}

.page-header p {
  font-size: 14px;
  color: #64748b;
  margin: 5px 0 0 0;
}

.export-btn {
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  border: none;
  border-radius: 8px;
}

.stats-grid {
  margin-bottom: 24px;
}

.stat-card {
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.5);
  transition: all 0.3s ease;
}

.stat-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.08);
}

.stat-content {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.stat-label {
  font-size: 13px;
  color: #94a3b8;
  margin: 0;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
  margin: 5px 0 0 0;
}

.stat-icon {
  width: 44px;
  height: 44px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.bg-indigo { background: linear-gradient(135deg, #6366f1, #818cf8); }
.bg-emerald { background: linear-gradient(135deg, #10b981, #34d399); }
.bg-amber { background: linear-gradient(135deg, #f59e0b, #fbbf24); }
.bg-violet { background: linear-gradient(135deg, #8b5cf6, #a78bfa); }
.bg-cyan { background: linear-gradient(135deg, #06b6d4, #22d3ee); }
.bg-pink { background: linear-gradient(135deg, #ec4899, #f472b6); }
.bg-green { background: linear-gradient(135deg, #22c55e, #4ade80); }
.bg-yellow { background: linear-gradient(135deg, #eab308, #facc15); }

.charts-row {
  margin-bottom: 24px;
}

.chart-card {
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.5);
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-title {
  font-weight: 600;
  color: #1e293b;
}

.card-subtitle {
  font-size: 12px;
  color: #94a3b8;
}

.bar-chart {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  height: 200px;
  padding: 20px 10px;
}

.bar-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.bar-wrapper {
  flex: 1;
  width: 100%;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  position: relative;
}

.bar {
  width: 80%;
  border-radius: 6px 6px 0 0;
  transition: height 0.5s cubic-bezier(0.4, 0, 0.2, 1);
  min-height: 4px;
}

.bar-count {
  position: absolute;
  bottom: 100%;
  font-size: 11px;
  color: #64748b;
  margin-bottom: 4px;
}

.bar-label {
  font-size: 11px;
  color: #64748b;
  margin-top: 8px;
}

.pie-chart {
  display: flex;
  align-items: center;
  gap: 30px;
  padding: 20px;
}

.pie-container {
  position: relative;
  width: 150px;
  height: 150px;
}

.pie {
  width: 100%;
  height: 100%;
  border-radius: 50%;
  background: conic-gradient(
    #10b981 0% 11%,
    #3b82f6 11% 44%,
    #f59e0b 44% 71%,
    #f97316 71% 78%,
    #ef4444 78% 100%
  );
  transition: transform 0.3s ease;
}

.pie:hover {
  transform: scale(1.05);
}

.pie-center {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 80px;
  height: 80px;
  background: white;
  border-radius: 50%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.pie-total {
  font-size: 24px;
  font-weight: 700;
  color: #1e293b;
}

.pie-label {
  font-size: 11px;
  color: #94a3b8;
}

.pie-legend {
  flex: 1;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.legend-dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
}

.legend-label {
  flex: 1;
  font-size: 13px;
  color: #475569;
}

.legend-value {
  font-size: 13px;
  font-weight: 600;
  color: #1e293b;
}

.table-card {
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.5);
}

.score-table {
  --el-table-header-text-color: #64748b;
  --el-table-row-hover-bg-color: rgba(99, 102, 241, 0.05);
}

.rank-tag {
  font-size: 14px;
}

.rank-text {
  font-size: 13px;
  color: #64748b;
}

.score-value {
  font-weight: 600;
  font-size: 14px;
}
</style>