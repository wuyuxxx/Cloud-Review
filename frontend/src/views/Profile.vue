<template>
  <div class="profile-page">
    <div class="profile-container">
      <div class="profile-card glass-card">
        <div class="profile-header">
          <div class="avatar-section">
            <div class="avatar">
              <component :is="icons.User" :size="48" />
            </div>
            <div class="user-info">
              <h2>{{ userInfo.nickname || userInfo.email }}</h2>
              <p class="role">{{ userInfo.role === 'admin' ? '管理员' : '普通用户' }}</p>
            </div>
          </div>
          
          <div class="credits-section">
            <div class="credits-card">
              <component :is="icons.Coins" :size="24" />
              <span class="credits-value">{{ userInfo.credits }}</span>
              <span class="credits-label">积分</span>
            </div>
          </div>
        </div>
        
        <div class="profile-content">
          <el-tabs v-model="activeTab">
            <el-tab-pane label="基本信息" name="basic">
              <el-form :model="basicForm" label-width="100px">
                <el-form-item label="邮箱">
                  <el-input :value="basicForm.email" disabled />
                </el-form-item>
                <el-form-item label="昵称">
                  <el-input v-model="basicForm.nickname" />
                </el-form-item>
                <el-form-item>
                  <el-button type="primary" @click="updateBasicInfo">保存修改</el-button>
                </el-form-item>
              </el-form>
            </el-tab-pane>
            
            <el-tab-pane label="修改密码" name="password">
              <el-form :model="passwordForm" label-width="100px" :rules="passwordRules" ref="passwordFormRef">
                <el-form-item label="旧密码" prop="oldPassword">
                  <el-input v-model="passwordForm.oldPassword" type="password" />
                </el-form-item>
                <el-form-item label="新密码" prop="newPassword">
                  <el-input v-model="passwordForm.newPassword" type="password" />
                </el-form-item>
                <el-form-item label="确认密码" prop="confirmPassword">
                  <el-input v-model="passwordForm.confirmPassword" type="password" />
                </el-form-item>
                <el-form-item>
                  <el-button type="primary" @click="changePassword">修改密码</el-button>
                </el-form-item>
              </el-form>
            </el-tab-pane>
            
            <el-tab-pane label="账号安全" name="security">
              <div class="security-list">
                <div class="security-item">
                  <div class="security-icon">
                    <component :is="icons.Mail" :size="20" />
                  </div>
                  <div class="security-info">
                    <span class="security-label">邮箱验证</span>
                    <span class="security-status verified">已验证</span>
                  </div>
                </div>
                <div class="security-item">
                  <div class="security-icon">
                    <component :is="icons.Safety" :size="20" />
                  </div>
                  <div class="security-info">
                    <span class="security-label">密码强度</span>
                    <span class="security-status strong">强</span>
                  </div>
                </div>
              </div>
            </el-tab-pane>
          </el-tabs>
        </div>
        
        <div class="profile-footer">
          <el-button type="danger" @click="handleLogout">退出登录</el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>import { ref, reactive, onMounted } from 'vue';
import { User, Coin, Comment, CreditCard } from '@element-plus/icons-vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { request } from '../utils/request';
const router = useRouter();
const icons = { User, Coins: Coin, Mail: Comment, Safety: CreditCard };
const activeTab = ref('basic');
const passwordFormRef = ref(null);
const userInfo = reactive({
 id: 0,
 email: '',
 nickname: '',
 avatar: '',
 role: 'user',
 credits: 0,
 status: 1,
 created_at: '',
 last_login_at: ''
});
const basicForm = reactive({
 email: '',
 nickname: ''
});
const passwordForm = reactive({
 oldPassword: '',
 newPassword: '',
 confirmPassword: ''
});
const passwordRules = {
 oldPassword: [{ required: true, message: '请输入旧密码', trigger: 'blur' }],
 newPassword: [
 { required: true, message: '请输入新密码', trigger: 'blur' },
 { min: 6, message: '密码长度至少为6位', trigger: 'blur' }
 ],
 confirmPassword: [
 { required: true, message: '请确认新密码', trigger: 'blur' },
 {
 validator: (rule, value, callback) => {
 if (value !== passwordForm.newPassword) {
 callback(new Error('两次输入的密码不一致'));
 }
 else {
 callback();
 }
 },
 trigger: 'blur'
 }
 ]
};
const loadUserInfo = async () => {
 try {
 const res = await request.get('/api/users/me');
 Object.assign(userInfo, res);
 basicForm.email = res.email;
 basicForm.nickname = res.nickname || '';
 }
 catch (error) {
 console.error('加载用户信息失败:', error);
 }
};
const updateBasicInfo = async () => {
 try {
 await request.put('/api/users/me', {
 nickname: basicForm.nickname
 });
 ElMessage.success('修改成功');
 loadUserInfo();
 }
 catch (error) {
 ElMessage.error('修改失败');
 }
};
const changePassword = async () => {
 if (!passwordFormRef.value)
 return;
 await passwordFormRef.value.validate(async (valid) => {
 if (!valid)
 return;
 try {
 await request.post('/api/users/me/change-password', {
 old_password: passwordForm.oldPassword,
 new_password: passwordForm.newPassword
 });
 ElMessage.success('密码修改成功，请重新登录');
 localStorage.removeItem('token');
 localStorage.removeItem('user');
 router.push('/login');
 }
 catch (error) {
 ElMessage.error(error.message || '密码修改失败');
 }
 });
};
const handleLogout = () => {
 localStorage.removeItem('token');
 localStorage.removeItem('user');
 ElMessage.success('已退出登录');
 router.push('/login');
};
onMounted(() => {
 loadUserInfo();
});
</script>

<style scoped>
.profile-page {
  min-height: 100vh;
  padding: 20px;
  background: linear-gradient(135deg, #f0f4ff 0%, #e0e7ff 100%);
}

.profile-container {
  max-width: 600px;
  margin: 0 auto;
}

.profile-card {
  padding: 30px;
  border-radius: 20px;
}

.profile-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 30px;
  padding-bottom: 20px;
  border-bottom: 1px solid rgba(0, 0, 0, 0.05);
}

.avatar-section {
  display: flex;
  align-items: center;
  gap: 16px;
}

.avatar {
  width: 80px;
  height: 80px;
  border-radius: 50%;
  background: linear-gradient(135deg, rgba(99, 102, 241, 0.2), rgba(139, 92, 246, 0.2));
  display: flex;
  align-items: center;
  justify-content: center;
  color: #6366f1;
}

.user-info h2 {
  font-size: 20px;
  font-weight: 600;
  margin: 0 0 4px 0;
}

.role {
  font-size: 13px;
  color: #64748b;
  margin: 0;
}

.credits-section {
  display: flex;
  gap: 12px;
}

.credits-card {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 20px;
  border-radius: 12px;
  background: linear-gradient(135deg, rgba(251, 191, 36, 0.1), rgba(245, 158, 11, 0.1));
  border: 1px solid rgba(251, 191, 36, 0.2);
}

.credits-card :deep(.el-icon) {
  color: #f59e0b;
}

.credits-value {
  font-size: 24px;
  font-weight: 700;
  color: #f59e0b;
}

.credits-label {
  font-size: 13px;
  color: #92400e;
}

.profile-content {
  margin-bottom: 20px;
}

.security-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.security-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 16px;
  background: rgba(0, 0, 0, 0.02);
  border-radius: 12px;
}

.security-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: rgba(34, 197, 94, 0.1);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #22c55e;
}

.security-info {
  flex: 1;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.security-label {
  font-size: 15px;
  color: #1e293b;
}

.security-status {
  font-size: 13px;
  padding: 4px 12px;
  border-radius: 20px;
}

.security-status.verified {
  background: rgba(34, 197, 94, 0.1);
  color: #22c55e;
}

.security-status.strong {
  background: rgba(99, 102, 241, 0.1);
  color: #6366f1;
}

.profile-footer {
  display: flex;
  justify-content: center;
  padding-top: 20px;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
}

.glass-card {
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border: 1px solid rgba(255, 255, 255, 0.6);
  box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.1);
}
</style>