<template>
  <div class="login-page">
    <div class="login-container">
      <div class="login-card glass-card">
        <div class="login-header">
          <div class="logo-section">
            <div class="logo-icon">
              <component :is="icons.DocumentText" :size="40" />
            </div>
            <h1>报告评分系统</h1>
            <p class="subtitle">智能评分，高效审阅</p>
          </div>
        </div>
        
        <div class="login-form">
          <el-form :model="form" :rules="rules" ref="formRef" @keyup.enter="handleLogin">
            <el-form-item prop="email">
              <el-input 
                v-model="form.email" 
                type="email" 
                placeholder="请输入邮箱"
                prefix-icon="User"
                size="large"
              />
            </el-form-item>
            
            <el-form-item prop="password">
              <el-input 
                v-model="form.password" 
                type="password" 
                placeholder="请输入密码"
                prefix-icon="Lock"
                size="large"
                show-password
              />
            </el-form-item>
            
            <el-form-item>
              <div class="captcha-wrapper">
                <el-input 
                  v-model="form.captcha" 
                  placeholder="请输入验证码"
                  size="large"
                  style="width: 60%"
                />
                <div class="captcha-img" @click="refreshCaptcha">
                  <span v-if="!captchaImage">{{ captchaCode }}</span>
                  <img v-else :src="captchaImage" />
                </div>
              </div>
            </el-form-item>
            
            <el-form-item>
              <el-button 
                type="primary" 
                size="large" 
                class="login-btn"
                :loading="loading"
                @click="handleLogin"
              >
                登录
              </el-button>
            </el-form-item>
            
            <div class="form-footer">
              <span class="register-link" @click="goRegister">还没有账号？立即注册</span>
            </div>
          </el-form>
        </div>
        
        <div class="login-footer">
          <p>© 2026 报告评分系统 · 智能审阅助手</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>import { ref, reactive, onMounted } from 'vue';
import { Document, User, Lock } from '@element-plus/icons-vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { request } from '../utils/request';
const router = useRouter();
const icons = { DocumentText: Document, User, Lock };
const formRef = ref(null);
const loading = ref(false);
const captchaCode = ref('');
const captchaImage = ref('');
const form = reactive({
 email: '',
 password: '',
 captcha: ''
});
const rules = {
 email: [
 { required: true, message: '请输入邮箱', trigger: 'blur' },
 { type: 'email', message: '请输入正确的邮箱格式', trigger: 'blur' }
 ],
 password: [
 { required: true, message: '请输入密码', trigger: 'blur' },
 { min: 6, message: '密码长度至少为6位', trigger: 'blur' }
 ],
 captcha: [
 { required: true, message: '请输入验证码', trigger: 'blur' }
 ]
};
const refreshCaptcha = () => {
 const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789';
 let code = '';
 for (let i = 0; i < 4; i++) {
 code += chars.charAt(Math.floor(Math.random() * chars.length));
 }
 captchaCode.value = code;
};
const handleLogin = async () => {
  if (!formRef.value) return;
  await formRef.value.validate(async (valid) => {
    if (!valid) return;
    if (form.captcha.toLowerCase() !== captchaCode.value.toLowerCase()) {
      ElMessage.error('验证码错误');
      refreshCaptcha();
      return;
    }
    loading.value = true;
    try {
      const res = await request.post('/api/auth/login', {
        email: form.email,
        password: form.password
      });
      if (res && res.success) {
        localStorage.setItem('token', res.access_token);
        localStorage.setItem('user', JSON.stringify(res.user));
        ElMessage.success('登录成功');
        router.push('/app');
      } else if (res && res.message) {
        ElMessage.error(res.message);
        refreshCaptcha();
      }
    } catch (error) {
      refreshCaptcha();
    } finally {
      loading.value = false;
    }
  });
};
const goRegister = () => {
 router.push('/register');
};
onMounted(() => {
 refreshCaptcha();
});
</script>

<style scoped>
.login-page {
  min-height: calc(100vh - 72px);
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  padding: 40px 20px;
  margin-top: 72px;
}

.login-container {
  width: 100%;
  max-width: 420px;
}

.login-card {
  padding: 40px;
  border-radius: 20px;
}

.login-header {
  text-align: center;
  margin-bottom: 30px;
}

.logo-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
}

.logo-icon {
  width: 80px;
  height: 80px;
  border-radius: 20px;
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.2), rgba(139, 92, 246, 0.2));
  display: flex;
  align-items: center;
  justify-content: center;
  color: #6366f1;
  box-shadow: 0 8px 32px rgba(99, 102, 241, 0.15);
}

.login-header h1 {
  font-size: 28px;
  font-weight: 700;
  margin: 0;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}

.subtitle {
  font-size: 14px;
  color: #64748b;
  margin: 0;
}

.login-form {
  margin-bottom: 20px;
}

.captcha-wrapper {
  display: flex;
  gap: 12px;
  align-items: center;
}

.captcha-img {
  width: 35%;
  height: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #f8fafc, #e2e8f0);
  border-radius: 8px;
  cursor: pointer;
  font-size: 18px;
  font-weight: bold;
  letter-spacing: 4px;
  color: #475569;
  user-select: none;
}

.captcha-img:hover {
  background: linear-gradient(135deg, #f1f5f9, #cbd5e1);
}

.login-btn {
  width: 100%;
  height: 48px;
  font-size: 16px;
  font-weight: 600;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  border: none;
}

.login-btn:hover {
  background: linear-gradient(135deg, #4f46e5, #7c3aed);
}

.form-footer {
  text-align: center;
}

.register-link {
  color: #6366f1;
  cursor: pointer;
  font-size: 14px;
}

.register-link:hover {
  color: #4f46e5;
  text-decoration: underline;
}

.login-footer {
  text-align: center;
  padding-top: 20px;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
}

.login-footer p {
  font-size: 12px;
  color: #94a3b8;
  margin: 0;
}

.glass-card {
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border: 1px solid rgba(255, 255, 255, 0.6);
  box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.25);
}
</style>