<script setup>
import { ref, onMounted, onUnmounted } from 'vue';
import { useRouter } from 'vue-router';
import { ElIcon } from 'element-plus';
import { 
  Document, Trophy, Clock, User, Histogram, 
  Download, CircleCheckFilled, Star, ArrowRight,
  TrendCharts
} from '@element-plus/icons-vue';

const router = useRouter();
const isLoaded = ref(false);
const scrollY = ref(0);
const activeFeature = ref(0);
const visibleSections = ref({});

const features = [
  {
    icon: Trophy,
    title: 'AI智能评分',
    subtitle: '基于大语言模型的深度分析',
    description: '利用先进的人工智能技术，对学生报告进行多维度智能评分，准确识别报告质量和学术水平。',
    features: ['智能维度提取', '证据自动匹配', '综合评分计算'],
    color: '#6366f1',
    gradient: 'linear-gradient(135deg, rgba(99, 102, 241, 0.1), rgba(139, 92, 246, 0.1))'
  },
  {
    icon: Trophy,
    title: '精准评分细则',
    subtitle: '灵活配置评分标准',
    description: '支持自定义评分维度和权重，教师可根据课程特点灵活设置评分细则，实现个性化评估。',
    features: ['多维评分体系', '权重自由配置', '细则模板管理'],
    color: '#10b981',
    gradient: 'linear-gradient(135deg, rgba(16, 185, 129, 0.1), rgba(52, 211, 153, 0.1))'
  },
  {
    icon: Clock,
    title: '高效批量处理',
    subtitle: '海量报告一键评分',
    description: '支持批量上传和处理学生报告，AI自动完成评分任务，大幅节省教师评估时间。',
    features: ['批量上传支持', '并行处理能力', '进度实时追踪'],
    color: '#f59e0b',
    gradient: 'linear-gradient(135deg, rgba(245, 158, 11, 0.1), rgba(251, 191, 36, 0.1))'
  },
  {
    icon: User,
    title: '数据安全保障',
    subtitle: '端到端加密保护',
    description: '采用企业级安全标准，用户数据加密存储，确保学生隐私和学术数据的绝对安全。',
    features: ['数据加密存储', '访问权限控制', '安全审计日志'],
    color: '#3b82f6',
    gradient: 'linear-gradient(135deg, rgba(59, 130, 246, 0.1), rgba(96, 165, 250, 0.1))'
  },
  {
    icon: Histogram,
    title: '深度数据分析',
    subtitle: '可视化统计报告',
    description: '自动生成详细的数据分析报告，包括平均分、标准差、成绩分布等，助力教学决策。',
    features: ['成绩统计分析', '可视化图表', '导出报告功能'],
    color: '#a855f7',
    gradient: 'linear-gradient(135deg, rgba(168, 85, 247, 0.1), rgba(192, 132, 252, 0.1))'
  },
  {
    icon: Document,
    title: '教师审阅工作台',
    subtitle: '人机协同评估',
    description: '提供友好的审阅界面，教师可查看AI评分结果并进行最终确认，实现人机协同评估。',
    features: ['AI评分展示', '教师批注功能', '成绩修改记录'],
    color: '#ec4899',
    gradient: 'linear-gradient(135deg, rgba(236, 72, 153, 0.1), rgba(244, 114, 182, 0.1))'
  }
];

const steps = [
  { icon: Download, title: '上传评分细则', desc: '定义评分维度和标准' },
  { icon: Document, title: '提交学生报告', desc: '批量上传待评分文档' },
  { icon: Trophy, title: 'AI自动评分', desc: '智能分析并生成结果' },
  { icon: CircleCheckFilled, title: '教师审阅确认', desc: '最终确认并导出成绩' }
];

const stats = [
  { value: '98%', label: '评分准确率', icon: Trophy },
  { value: '50x', label: '效率提升', icon: TrendCharts },
  { value: '10万+', label: '处理报告', icon: Document },
  { value: '1000+', label: '合作院校', icon: User }
];

const handleScroll = () => {
  scrollY.value = window.scrollY;
};

const setupScrollAnimations = () => {
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          const id = entry.target.getAttribute('data-animate');
          if (id) {
            visibleSections.value[id] = true;
          }
        }
      });
    },
    {
      threshold: 0.1,
      rootMargin: '0px 0px -50px 0px'
    }
  );

  document.querySelectorAll('[data-animate]').forEach((el) => {
    observer.observe(el);
  });
};

const goToLogin = () => {
  router.push('/login');
};

const goToRegister = () => {
  router.push('/register');
};

const scrollToSection = (id) => {
  const element = document.getElementById(id);
  if (element) {
    element.scrollIntoView({ behavior: 'smooth' });
  }
};

onMounted(() => {
  window.addEventListener('scroll', handleScroll);
  setTimeout(() => {
    isLoaded.value = true;
  }, 100);
  
  setInterval(() => {
    activeFeature.value = (activeFeature.value + 1) % features.length;
  }, 4000);
  
  setTimeout(() => {
    setupScrollAnimations();
  }, 100);
});

onUnmounted(() => {
  window.removeEventListener('scroll', handleScroll);
});
</script>

<template>
  <div class="landing-page">
    <section class="hero-section">
      <div class="hero-bg">
        <div class="bg-blob bg-blob-1"></div>
        <div class="bg-blob bg-blob-2"></div>
        <div class="bg-blob bg-blob-3"></div>
        <div class="bg-grid"></div>
      </div>
      
      <div class="hero-content" :class="{ loaded: isLoaded }">
        <div class="hero-text">
          <div class="hero-badge">
            <Star :size="14" />
            <span>AI驱动的智能评审系统</span>
          </div>
          
          <h1 class="hero-title">
            让学术评估更
            <span class="gradient-text">智能</span>、
            <span class="gradient-text">高效</span>、
            <span class="gradient-text">公平</span>
          </h1>
          
          <p class="hero-subtitle">
            小星评审是一款基于人工智能的论文评分系统，帮助教师快速、准确地评估学生报告，
            大幅提升教学评估效率和质量。
          </p>
          
          <div class="hero-actions">
            <button class="btn-primary" @click="goToRegister">
              免费开始使用
              <ArrowRight :size="16" />
            </button>
            <button class="btn-secondary" @click="scrollToSection('features')">
              了解更多
            </button>
          </div>
          
          <div class="hero-stats">
            <div v-for="stat in stats" :key="stat.label" class="hero-stat">
              <div class="stat-icon" :style="{ background: `linear-gradient(135deg, ${stat.color || '#6366f1'}20, ${stat.color || '#8b5cf6'}20)` }">
                <component :is="stat.icon" :size="18" :color="stat.color || '#6366f1'" />
              </div>
              <div class="stat-info">
                <span class="stat-value">{{ stat.value }}</span>
                <span class="stat-label">{{ stat.label }}</span>
              </div>
            </div>
          </div>
        </div>
        
        <div class="hero-visual">
          <div class="visual-card">
            <div class="card-header">
              <div class="card-dot"></div>
              <div class="card-dot"></div>
              <div class="card-dot"></div>
            </div>
            <div class="card-content">
              <div class="mock-report">
                <div class="report-header">
                  <span class="report-title">学生报告评分结果</span>
                  <span class="report-score">85</span>
                </div>
                <div class="report-dimensions">
                  <div class="dim-bar">
                    <span class="dim-name">内容质量</span>
                    <div class="dim-fill" style="width: 90%"></div>
                    <span class="dim-score">90</span>
                  </div>
                  <div class="dim-bar">
                    <span class="dim-name">结构完整性</span>
                    <div class="dim-fill" style="width: 85%"></div>
                    <span class="dim-score">85</span>
                  </div>
                  <div class="dim-bar">
                    <span class="dim-name">创新性</span>
                    <div class="dim-fill" style="width: 78%"></div>
                    <span class="dim-score">78</span>
                  </div>
                </div>
                <div class="report-comment">
                  <Trophy :size="14" />
                  <span>AI评语：报告结构清晰，论证充分...</span>
                </div>
              </div>
            </div>
          </div>
          
          <div class="floating-elements">
            <div class="float-item float-item-1">
              <Trophy :size="24" />
              <span>智能分析</span>
            </div>
            <div class="float-item float-item-2">
              <TrendCharts :size="24" />
              <span>数据分析</span>
            </div>
            <div class="float-item float-item-3">
              <User :size="24" />
              <span>安全加密</span>
            </div>
          </div>
        </div>
      </div>
      
      <div class="scroll-indicator">
        <div class="scroll-dot"></div>
        <span>向下滚动</span>
      </div>
    </section>
    
    <section id="features" class="features-section" :class="{ visible: visibleSections.features }" data-animate="features">
      <div class="section-header animate-fade-in">
        <div class="section-badge">
          <Star :size="14" />
          <span>核心功能</span>
        </div>
        <h2 class="section-title">为什么选择小星评审？</h2>
        <p class="section-subtitle">我们提供全方位的智能评分解决方案，助力教学评估数字化转型</p>
      </div>
      
      <div class="features-grid">
        <div 
          v-for="(feature, index) in features" 
          :key="feature.title"
          class="feature-card animate-slide-up"
          :class="{ active: index === activeFeature }"
          :style="{ '--feature-color': feature.color, '--delay': `${index * 0.1}s` }"
        >
          <div class="feature-icon" :style="{ background: feature.gradient }">
            <component :is="feature.icon" :size="32" :color="feature.color" />
          </div>
          
          <div class="feature-content">
            <h3 class="feature-title">{{ feature.title }}</h3>
            <p class="feature-subtitle">{{ feature.subtitle }}</p>
            <p class="feature-description">{{ feature.description }}</p>
            
            <ul class="feature-list">
              <li v-for="f in feature.features" :key="f">
                <CheckCircle :size="14" :color="feature.color" />
                <span>{{ f }}</span>
              </li>
            </ul>
          </div>
          
          <div class="feature-glow"></div>
        </div>
      </div>
    </section>
    
    <section id="how-it-works" class="how-it-works-section" :class="{ visible: visibleSections.howItWorks }" data-animate="howItWorks">
      <div class="section-header animate-fade-in">
        <div class="section-badge">
          <Trophy :size="14" />
          <span>使用流程</span>
        </div>
        <h2 class="section-title">简单四步，完成智能评分</h2>
        <p class="section-subtitle">无需复杂操作，轻松上手使用</p>
      </div>
      
      <div class="steps-container">
        <div class="steps-line"></div>
        
        <div v-for="(step, index) in steps" :key="step.title" class="step-card animate-slide-up" :style="{ '--delay': `${index * 0.15}s` }">
          <div class="step-number">{{ index + 1 }}</div>
          <div class="step-icon">
            <component :is="step.icon" :size="28" />
          </div>
          <h3 class="step-title">{{ step.title }}</h3>
          <p class="step-desc">{{ step.desc }}</p>
        </div>
      </div>
      
      <div class="cta-section">
        <div class="cta-content">
          <h3>准备好开始了吗？</h3>
          <p>立即注册，体验AI智能评分的强大功能</p>
        </div>
        <button class="btn-primary" @click="goToRegister">
          免费注册
          <ArrowRight :size="16" />
        </button>
      </div>
    </section>
    
    <section id="pricing" class="pricing-section" :class="{ visible: visibleSections.pricing }" data-animate="pricing">
      <div class="section-header animate-fade-in">
        <div class="section-badge">
          <Trophy :size="14" />
          <span>价格方案</span>
        </div>
        <h2 class="section-title">灵活的定价策略</h2>
        <p class="section-subtitle">满足不同规模院校和教师的需求</p>
      </div>
      
      <div class="pricing-grid">
        <div class="pricing-card animate-slide-up" :style="{ '--delay': '0s' }">
          <div class="pricing-badge">免费</div>
          <h3 class="pricing-title">基础版</h3>
          <div class="pricing-price">
            <span class="price-symbol">¥</span>
            <span class="price-value">0</span>
            <span class="price-period">/月</span>
          </div>
          <p class="pricing-desc">适合个人教师和小型课程使用</p>
          
          <ul class="pricing-features">
            <li><CheckCircle :size="16" color="#10b981" /> 每月50份报告评分</li>
            <li><CheckCircle :size="16" color="#10b981" /> 基础评分维度</li>
            <li><CheckCircle :size="16" color="#10b981" /> AI评分结果查看</li>
            <li><CheckCircle :size="16" color="#10b981" /> 基础数据统计</li>
            <li><CheckCircle :size="16" color="#10b981" /> 邮件技术支持</li>
          </ul>
          
          <button class="btn-outline" @click="goToRegister">
            免费开始
          </button>
        </div>
        
        <div class="pricing-card popular animate-slide-up" :style="{ '--delay': '0.15s' }">
          <div class="popular-badge">推荐</div>
          <div class="pricing-badge">专业</div>
          <h3 class="pricing-title">专业版</h3>
          <div class="pricing-price">
            <span class="price-symbol">¥</span>
            <span class="price-value">199</span>
            <span class="price-period">/月</span>
          </div>
          <p class="pricing-desc">适合中型课程和院系使用</p>
          
          <ul class="pricing-features">
            <li><CheckCircle :size="16" color="#10b981" /> 每月500份报告评分</li>
            <li><CheckCircle :size="16" color="#10b981" /> 自定义评分维度</li>
            <li><CheckCircle :size="16" color="#10b981" /> 教师审阅工作台</li>
            <li><CheckCircle :size="16" color="#10b981" /> 高级数据分析报告</li>
            <li><CheckCircle :size="16" color="#10b981" /> 优先技术支持</li>
            <li><CheckCircle :size="16" color="#10b981" /> 批量导入导出</li>
          </ul>
          
          <button class="btn-primary" @click="goToRegister">
            立即升级
          </button>
        </div>
        
        <div class="pricing-card animate-slide-up" :style="{ '--delay': '0.3s' }">
          <div class="pricing-badge">企业</div>
          <h3 class="pricing-title">企业版</h3>
          <div class="pricing-price">
            <span class="price-symbol">¥</span>
            <span class="price-value">定制</span>
            <span class="price-period"></span>
          </div>
          <p class="pricing-desc">适合高校和大型教育机构</p>
          
          <ul class="pricing-features">
            <li><CheckCircle :size="16" color="#10b981" /> 无限报告评分</li>
            <li><CheckCircle :size="16" color="#10b981" /> 全部功能开放</li>
            <li><CheckCircle :size="16" color="#10b981" /> 私有化部署</li>
            <li><CheckCircle :size="16" color="#10b981" /> 专属客户成功经理</li>
            <li><CheckCircle :size="16" color="#10b981" /> SLA服务保障</li>
            <li><CheckCircle :size="16" color="#10b981" /> 定制开发支持</li>
          </ul>
          
          <button class="btn-outline" @click="scrollToSection('about')">
            联系我们
          </button>
        </div>
      </div>
    </section>
    
    <section id="about" class="about-section" :class="{ visible: visibleSections.about }" data-animate="about">
      <div class="about-content">
        <div class="about-text animate-fade-in">
          <div class="section-badge">
            <User :size="14" />
            <span>关于我们</span>
          </div>
          <h2 class="section-title">致力于推动教育数字化</h2>
          <p class="about-desc">
            小星评审团队由教育技术专家和AI工程师组成，我们深知教学评估的痛点和挑战。
            凭借对教育领域的深刻理解和先进的人工智能技术，我们致力于打造最专业的智能评分系统，
            帮助教师从繁琐的评估工作中解脱出来，专注于更有价值的教学活动。
          </p>
          <p class="about-desc">
            我们相信，AI技术能够为教育带来革命性的改变，让每一份学生报告都得到公正、准确的评价，
            让教学评估变得更高效、更透明、更有价值。
          </p>
          <div class="about-contact">
            <a href="mailto:contact@xiaoxing.com" class="contact-item">
              <span>联系邮箱</span>
              <span class="contact-value">contact@xiaoxing.com</span>
            </a>
            <a href="tel:400-888-8888" class="contact-item">
              <span>服务热线</span>
              <span class="contact-value">400-888-8888</span>
            </a>
          </div>
        </div>
        
        <div class="about-visual">
          <div class="about-card">
            <div class="about-icon">
              <Target :size="48" color="#6366f1" />
            </div>
            <h3>我们的使命</h3>
            <p>用AI技术提升教育评估效率，让每一位教师都能专注于教学</p>
          </div>
          <div class="about-card">
            <div class="about-icon">
              <Trophy :size="48" color="#f59e0b" />
            </div>
            <h3>我们的愿景</h3>
            <p>成为全球领先的智能教育评估平台</p>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.landing-page {
  min-height: 100vh;
}

.hero-section {
  min-height: 100vh;
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  padding: 0 24px;
}

.hero-bg {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: linear-gradient(135deg, #f0f4ff 0%, #f5f3ff 50%, #f0f9ff 100%);
}

.bg-blob {
  position: absolute;
  border-radius: 50%;
  opacity: 0.3;
  animation: blobFloat 8s ease-in-out infinite;
}

.bg-blob-1 {
  width: 600px;
  height: 600px;
  background: rgba(99, 102, 241, 0.08);
  top: -200px;
  left: -100px;
  animation-delay: 0s;
}

.bg-blob-2 {
  width: 500px;
  height: 500px;
  background: rgba(139, 92, 246, 0.1);
  bottom: -150px;
  right: -50px;
  animation-delay: -2s;
}

.bg-blob-3 {
  width: 400px;
  height: 400px;
  background: rgba(96, 165, 250, 0.08);
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  animation-delay: -4s;
}

.bg-grid {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background-image: 
    linear-gradient(rgba(99,102,241,0.03) 1px, transparent 1px),
    linear-gradient(90deg, rgba(99,102,241,0.03) 1px, transparent 1px);
  background-size: 60px 60px;
}

.hero-content {
  position: relative;
  z-index: 10;
  max-width: 1400px;
  width: 100%;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 48px;
  opacity: 0;
  transform: translateY(30px);
  transition: all 0.8s cubic-bezier(0.4, 0, 0.2, 1);
}

.hero-content.loaded {
  opacity: 1;
  transform: translateY(0);
}

.hero-text {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.hero-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  background: rgba(99, 102, 241, 0.1);
  border-radius: 20px;
  font-size: 13px;
  color: #6366f1;
  width: fit-content;
}

.hero-title {
  font-size: 48px;
  font-weight: 800;
  color: #1e293b;
  line-height: 1.1;
  margin: 0;
}

.gradient-text {
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.hero-subtitle {
  font-size: 18px;
  color: #64748b;
  line-height: 1.6;
  margin: 0;
  max-width: 500px;
}

.hero-actions {
  display: flex;
  gap: 16px;
}

.btn-primary {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 14px 32px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: white;
  border: none;
  border-radius: 16px;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 8px 24px rgba(99, 102, 241, 0.3);
}

.btn-primary:hover {
  transform: translateY(-4px);
  box-shadow: 0 12px 36px rgba(99, 102, 241, 0.4);
}

.btn-secondary {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 14px 32px;
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
  border: 1px solid rgba(99, 102, 241, 0.2);
  border-radius: 16px;
  font-size: 15px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.btn-secondary:hover {
  background: rgba(99, 102, 241, 0.15);
}

.hero-stats {
  display: flex;
  gap: 32px;
  margin-top: 16px;
}

.hero-stat {
  display: flex;
  align-items: center;
  gap: 12px;
}

.stat-icon {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.stat-info {
  display: flex;
  flex-direction: column;
}

.stat-value {
  font-size: 20px;
  font-weight: 700;
  color: #1e293b;
}

.stat-label {
  font-size: 12px;
  color: #64748b;
}

.hero-visual {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
}

.visual-card {
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(20px);
  border-radius: 20px;
  padding: 24px;
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.2);
  width: 100%;
  max-width: 400px;
}

.card-header {
  display: flex;
  gap: 8px;
  margin-bottom: 20px;
}

.card-dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #e5e7eb;
}

.card-dot:first-child {
  background: #ef4444;
}

.card-dot:nth-child(2) {
  background: #f59e0b;
}

.card-dot:nth-child(3) {
  background: #10b981;
}

.mock-report {
  background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
  border-radius: 12px;
  padding: 20px;
}

.report-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.report-title {
  font-size: 14px;
  font-weight: 600;
  color: #374151;
}

.report-score {
  font-size: 32px;
  font-weight: 800;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.report-dimensions {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 16px;
}

.dim-bar {
  display: flex;
  align-items: center;
  gap: 12px;
}

.dim-name {
  font-size: 12px;
  color: #64748b;
  width: 80px;
  flex-shrink: 0;
}

.dim-fill {
  flex: 1;
  height: 8px;
  background: linear-gradient(90deg, #6366f1, #8b5cf6);
  border-radius: 4px;
  transition: width 1s ease;
}

.dim-score {
  font-size: 12px;
  font-weight: 600;
  color: #6366f1;
  width: 30px;
  text-align: right;
}

.report-comment {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
  color: #64748b;
  padding-top: 12px;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
}

.floating-elements {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  pointer-events: none;
}

.float-item {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 12px 16px;
  background: rgba(99, 102, 241, 0.08);
  border: 1px solid rgba(99, 102, 241, 0.1);
  border-radius: 12px;
  color: #6366f1;
  font-size: 12px;
  animation: floatMove 6s ease-in-out infinite;
}

.float-item-1 {
  top: 20%;
  right: -40px;
  animation-delay: 0s;
}

.float-item-2 {
  bottom: 30%;
  left: -40px;
  animation-delay: -2s;
}

.float-item-3 {
  top: 60%;
  right: 20px;
  animation-delay: -4s;
}

.scroll-indicator {
  position: absolute;
  bottom: 48px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: #94a3b8;
  font-size: 12px;
  animation: bounce 2s ease-in-out infinite;
}

.scroll-dot {
  width: 8px;
  height: 8px;
  background: #94a3b8;
  border-radius: 50%;
}

.section-header {
  text-align: center;
  margin-bottom: 48px;
}

.section-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 6px 14px;
  background: rgba(99, 102, 241, 0.1);
  border-radius: 16px;
  font-size: 12px;
  font-weight: 500;
  color: #6366f1;
  margin-bottom: 16px;
}

.section-title {
  font-size: 36px;
  font-weight: 700;
  color: #1e293b;
  margin: 0 0 12px;
}

.section-subtitle {
  font-size: 16px;
  color: #64748b;
  margin: 0;
  max-width: 500px;
  margin: 0 auto;
}

.features-section {
  padding: 80px 24px;
  background: white;
}

.features-grid {
  max-width: 1400px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 24px;
}

.feature-card {
  position: relative;
  padding: 32px;
  background: #f8fafc;
  border-radius: 20px;
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
  overflow: hidden;
}

.feature-card:hover,
.feature-card.active {
  background: white;
  transform: translateY(-8px);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.08);
}

.feature-icon {
  width: 64px;
  height: 64px;
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 20px;
  transition: all 0.3s ease;
}

.feature-card:hover .feature-icon,
.feature-card.active .feature-icon {
  transform: scale(1.1);
}

.feature-content {
  position: relative;
  z-index: 2;
}

.feature-title {
  font-size: 20px;
  font-weight: 600;
  color: #1e293b;
  margin: 0 0 8px;
}

.feature-subtitle {
  font-size: 14px;
  color: #6366f1;
  font-weight: 500;
  margin: 0 0 12px;
}

.feature-description {
  font-size: 14px;
  color: #64748b;
  line-height: 1.6;
  margin: 0 0 16px;
}

.feature-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.feature-list li {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: #475569;
}

.feature-glow {
  position: absolute;
  top: -50%;
  right: -50%;
  width: 200px;
  height: 200px;
  background: radial-gradient(circle, var(--feature-color)10, transparent 70%);
  opacity: 0;
  transition: opacity 0.4s ease;
}

.feature-card:hover .feature-glow,
.feature-card.active .feature-glow {
  opacity: 1;
}

.how-it-works-section {
  padding: 80px 24px;
  background: linear-gradient(135deg, #f0f4ff 0%, #f5f3ff 50%, #f0f9ff 100%);
}

.steps-container {
  position: relative;
  max-width: 1000px;
  margin: 0 auto;
  padding: 40px 0;
}

.steps-line {
  position: absolute;
  top: 48px;
  left: 0;
  right: 0;
  height: 2px;
  background: linear-gradient(90deg, #e2e8f0, #6366f1, #e2e8f0);
}

.step-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 24px;
}

.step-number {
  position: absolute;
  top: -8px;
  left: 50%;
  transform: translateX(-50%);
  width: 32px;
  height: 32px;
  background: white;
  border: 2px solid #6366f1;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 700;
  color: #6366f1;
  z-index: 2;
}

.step-icon {
  width: 64px;
  height: 64px;
  background: white;
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #6366f1;
  margin-bottom: 16px;
  box-shadow: 0 4px 16px rgba(99, 102, 241, 0.15);
}

.step-title {
  font-size: 18px;
  font-weight: 600;
  color: #1e293b;
  margin: 0 0 8px;
}

.step-desc {
  font-size: 14px;
  color: #64748b;
  margin: 0;
}

.cta-section {
  max-width: 600px;
  margin: 48px auto 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 32px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  border-radius: 20px;
  box-shadow: 0 16px 48px rgba(99, 102, 241, 0.3);
}

.cta-content h3 {
  font-size: 20px;
  font-weight: 600;
  color: white;
  margin: 0 0 8px;
}

.cta-content p {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.8);
  margin: 0;
}

.pricing-section {
  padding: 80px 24px;
  background: white;
}

.pricing-grid {
  max-width: 1200px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 24px;
}

.pricing-card {
  position: relative;
  padding: 32px;
  background: #f8fafc;
  border-radius: 20px;
  border: 2px solid transparent;
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
}

.pricing-card:hover {
  background: white;
  border-color: #e2e8f0;
  transform: translateY(-4px);
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.06);
}

.pricing-card.popular {
  background: white;
  border-color: #6366f1;
  box-shadow: 0 16px 48px rgba(99, 102, 241, 0.15);
}

.popular-badge {
  position: absolute;
  top: -12px;
  left: 50%;
  transform: translateX(-50%);
  padding: 4px 16px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: white;
  font-size: 11px;
  font-weight: 600;
  border-radius: 10px;
}

.pricing-badge {
  display: inline-block;
  padding: 4px 12px;
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
  font-size: 12px;
  font-weight: 600;
  border-radius: 8px;
  margin-bottom: 16px;
}

.pricing-title {
  font-size: 20px;
  font-weight: 600;
  color: #1e293b;
  margin: 0 0 16px;
}

.pricing-price {
  display: flex;
  align-items: baseline;
  gap: 4px;
  margin-bottom: 8px;
}

.price-symbol {
  font-size: 24px;
  font-weight: 600;
  color: #475569;
}

.price-value {
  font-size: 48px;
  font-weight: 800;
  color: #1e293b;
}

.price-period {
  font-size: 14px;
  color: #64748b;
}

.pricing-desc {
  font-size: 14px;
  color: #64748b;
  margin: 0 0 24px;
}

.pricing-features {
  list-style: none;
  padding: 0;
  margin: 0 0 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.pricing-features li {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 14px;
  color: #475569;
}

.btn-outline {
  display: block;
  width: 100%;
  padding: 14px;
  background: transparent;
  color: #6366f1;
  border: 2px solid #6366f1;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s ease;
}

.btn-outline:hover {
  background: #6366f1;
  color: white;
}

.about-section {
  padding: 80px 24px;
  background: linear-gradient(135deg, #1e293b, #0f172a);
}

.about-content {
  max-width: 1200px;
  margin: 0 auto;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 48px;
}

.about-text .section-badge {
  background: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.8);
}

.about-text .section-title {
  color: white;
}

.about-desc {
  font-size: 16px;
  color: rgba(255, 255, 255, 0.7);
  line-height: 1.7;
  margin: 0 0 16px;
}

.about-contact {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 24px;
}

.contact-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: rgba(255, 255, 255, 0.05);
  border-radius: 10px;
  color: rgba(255, 255, 255, 0.7);
  text-decoration: none;
  font-size: 14px;
  transition: all 0.2s ease;
}

.contact-item:hover {
  background: rgba(255, 255, 255, 0.1);
}

.contact-value {
  color: white;
  font-weight: 500;
}

.about-visual {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.about-card {
  padding: 32px;
  background: rgba(255, 255, 255, 0.05);
  border-radius: 16px;
  text-align: center;
}

.about-icon {
  width: 64px;
  height: 64px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 16px;
}

.about-card h3 {
  font-size: 18px;
  font-weight: 600;
  color: white;
  margin: 0 0 8px;
}

.about-card p {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.6);
  line-height: 1.6;
  margin: 0;
}

@keyframes blobFloat {
  0%, 100% {
    transform: translate(0, 0) scale(1);
  }
  33% {
    transform: translate(30px, -30px) scale(1.1);
  }
  66% {
    transform: translate(-20px, 20px) scale(0.95);
  }
}

@keyframes floatMove {
  0%, 100% {
    transform: translate(0, 0);
    opacity: 0.6;
  }
  50% {
    transform: translate(10px, -10px);
    opacity: 1;
  }
}

@keyframes bounce {
  0%, 100% {
    transform: translateX(-50%) translateY(0);
  }
  50% {
    transform: translateX(-50%) translateY(10px);
  }
}

@media (max-width: 900px) {
  .hero-content {
    grid-template-columns: 1fr;
    text-align: center;
  }
  
  .hero-title {
    font-size: 36px;
  }
  
  .hero-actions {
    justify-content: center;
  }
  
  .hero-stats {
    justify-content: center;
    flex-wrap: wrap;
  }
  
  .features-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  
  .steps-container {
    padding: 24px 0;
  }
  
  .steps-line {
    display: none;
  }
  
  .pricing-grid {
    grid-template-columns: 1fr;
  }
  
  .about-content {
    grid-template-columns: 1fr;
  }
  
  .cta-section {
    flex-direction: column;
    gap: 16px;
    text-align: center;
  }
}

@media (max-width: 640px) {
  .hero-title {
    font-size: 28px;
  }
  
  .features-grid {
    grid-template-columns: 1fr;
  }
  
  .hero-stats {
    gap: 20px;
  }
}

.animate-fade-in {
  opacity: 0;
  transform: translateY(20px);
  transition: all 0.6s cubic-bezier(0.4, 0, 0.2, 1);
}

.animate-slide-up {
  opacity: 0;
  transform: translateY(30px);
  transition: all 0.6s cubic-bezier(0.4, 0, 0.2, 1);
  transition-delay: var(--delay, 0s);
}

.features-section.visible .animate-fade-in,
.how-it-works-section.visible .animate-fade-in,
.pricing-section.visible .animate-fade-in,
.about-section.visible .animate-fade-in {
  opacity: 1;
  transform: translateY(0);
}

.features-section.visible .animate-slide-up,
.how-it-works-section.visible .animate-slide-up,
.pricing-section.visible .animate-slide-up,
.about-section.visible .animate-slide-up {
  opacity: 1;
  transform: translateY(0);
}
</style>