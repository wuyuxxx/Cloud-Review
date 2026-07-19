import axios from 'axios';
import { ElMessage } from 'element-plus';
import router from '../router';

const instance = axios.create({
  timeout: 120000,
});

instance.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    
    if (!(config.data instanceof FormData)) {
      config.headers['Content-Type'] = 'application/json';
    }
    
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

instance.interceptors.response.use(
  (response) => {
    return response.data;
  },
  (error) => {
    const status = error.response?.status;
    const url = error.response?.config?.url || '';
    
    if (status === 401) {
      if (!url.startsWith('/api/auth/')) {
        localStorage.removeItem('token');
        localStorage.removeItem('user');
        ElMessage.error('登录已过期，请重新登录');
        router.push('/login');
      } else {
        ElMessage.error(error.response?.data?.detail || error.response?.data?.message || '登录失败');
      }
    } else if (status === 403) {
      ElMessage.error('无权访问');
    } else if (status === 404) {
      ElMessage.error('资源不存在');
    } else if (status === 500) {
      ElMessage.error('服务器错误');
    } else if (status === 400) {
      ElMessage.error(error.response?.data?.detail || error.response?.data?.message || '请求参数错误');
    } else if (status === 422) {
      ElMessage.error(error.response?.data?.detail || error.response?.data?.message || '请求参数校验失败');
    } else {
      ElMessage.error(error.response?.data?.message || error.message || '请求失败');
    }
    
    return Promise.reject(error);
  }
);

export const request = instance;

export const get = (url, params) => instance.get(url, { params });
export const post = (url, data) => instance.post(url, data);
export const put = (url, data) => instance.put(url, data);
export const del = (url) => instance.delete(url);