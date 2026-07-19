<template>
  <div class="register-page">
    <div class="register-container">
      <div class="register-card glass-card">
        <div class="register-header">
          <div class="logo-section">
            <div class="logo-icon">
              <component :is="icons.UserPlus" :size="40" />
            </div>
            <h1>创建账号</h1>
            <p class="subtitle">开启智能评分之旅</p>
          </div>
        </div>
        
        <div class="register-form">
          <el-form :model="form" :rules="rules" ref="formRef" @keyup.enter="handleRegister">
            <el-form-item prop="email">
              <el-input 
                v-model="form.email" 
                type="email" 
                placeholder="请输入邮箱"
                prefix-icon="User"
                size="large"
              />
            </el-form-item>
            
            <el-form-item prop="nickname">
              <el-input 
                v-model="form.nickname" 
                placeholder="请输入昵称（可选）"
                prefix-icon="User"
                size="large"
              />
            </el-form-item>
            
            <el-form-item prop="password">
              <el-input 
                v-model="form.password" 
                type="password" 
                placeholder="请输入密码（至少6位）"
                prefix-icon="Lock"
                size="large"
                show-password
              />
            </el-form-item>
            
            <el-form-item prop="confirmPassword">
              <el-input 
                v-model="form.confirmPassword" 
                type="password" 
                placeholder="请确认密码"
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
                  <span>{{ captchaCode }}</span>
                </div>
              </div>
            </el-form-item>
            
            <el-form-item>
              <el-checkbox v-model="form.agree">
                我已阅读并同意<a href="#" class="agreement-link">《用户协议》</a>和<a href="#" class="agreement-link">《隐私政策》</a>
              </el-checkbox>
            </el-form-item>
            
            <el-form-item>
              <el-button 
                type="primary" 
                size="large" 
                class="register-btn"
                :loading="loading"
                @click="handleRegister"
              >
                注册
              </el-button>
            </el-form-item>
            
            <div class="form-footer">
              <span class="login-link" @click="goLogin">已有账号？立即登录</span>
            </div>
          </el-form>
        </div>
        
        <div class="register-footer">
          <p>© 2026 报告评分系统 · 智能审阅助手</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>import { ref, reactive, onMounted } from 'vue';
import { Plus, User, Lock } from '@element-plus/icons-vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { request } from '../utils/request';
const router = useRouter();
const icons = { UserPlus: Plus, User, Lock };
const formRef = ref(null);
const loading = ref(false);
const captchaCode = ref('');
const form = reactive({
 email: '',
 nickname: '',
 password: '',
 confirmPassword: '',
 captcha: '',
 agree: false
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
 confirmPassword: [
 { required: true, message: '请确认密码', trigger: 'blur' },
 { validator: validateConfirmPassword, trigger: 'blur' }
 ]
};
const validateConfirmPassword = (rule, value, callback) => {
 if (value !== form.password) {
 callback(new Error('两次输入的密码不一致'));
 }
 else {
 callback();
 }
};
const refreshCaptcha = () => {
 const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789';
 let code = '';
 for (let i = 0; i < 4; i++) {
 code += chars.charAt(Math.floor(Math.random() * chars.length));
 }
 captchaCode.value = code;
};
const handleRegister = async () => {
  if (!formRef.value) return;
  await formRef.value.validate(async (valid) => {
    if (!valid) return;
    if (!form.agree) {
      ElMessage.error('请阅读并同意用户协议和隐私政策');
      return;
    }
    if (form.captcha.toLowerCase() !== captchaCode.value.toLowerCase()) {
      ElMessage.error('验证码错误');
      refreshCaptcha();
      return;
    }
    loading.value = true;
    try {
      const res = await request.post('/api/auth/register', {
        email: form.email,
        password: form.password,
        nickname: form.nickname
      });
      if (res && (res.success || res.message === '注册成功')) {
        ElMessage.success('注册成功，请登录');
        router.push('/login');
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
const goLogin = () => {
 router.push('/login');
};
onMounted(() => {
 refreshCaptcha();
});
</script>

<style scoped>
.register-page {
  min-height: calc(100vh - 72px);
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  padding: 40px 20px;
  margin-top: 72px;
}

.register-container {
  width: 100%;
  max-width: 420px;
}

.register-card {
  padding: 40px;
  border-radius: 20px;
}

.register-header {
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

.register-header h1 {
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

.register-form {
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

.register-btn {
  width: 100%;
  height: 48px;
  font-size: 16px;
  font-weight: 600;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  border: none;
}

.register-btn:hover {
  background: linear-gradient(135deg, #4f46e5, #7c3aed);
}

.agreement-link {
  color: #6366f1;
  text-decoration: none;
}

.agreement-link:hover {
  color: #4f46e5;
  text-decoration: underline;
}

.form-footer {
  text-align: center;
}

.login-link {
  color: #6366f1;
  cursor: pointer;
  font-size: 14px;
}

.login-link:hover {
  color: #4f46e5;
  text-decoration: underline;
}

.register-footer {
  text-align: center;
  padding-top: 20px;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
}

.register-footer p {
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