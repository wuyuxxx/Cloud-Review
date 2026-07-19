import { createRouter, createWebHistory } from 'vue-router';

const routes = [
  {
    path: '/',
    name: 'Landing',
    component: () => import('../layouts/LandingLayout.vue'),
    children: [
      {
        path: '',
        name: 'LandingHome',
        component: () => import('../views/Landing.vue'),
        meta: { requiresAuth: false }
      },
      {
        path: 'login',
        name: 'Login',
        component: () => import('../views/Login.vue'),
        meta: { requiresAuth: false }
      },
      {
        path: 'register',
        name: 'Register',
        component: () => import('../views/Register.vue'),
        meta: { requiresAuth: false }
      }
    ]
  },
  {
    path: '/app',
    name: 'App',
    component: () => import('../layouts/AppLayout.vue'),
    children: [
      {
        path: '',
        name: 'Home',
        component: () => import('../views/Home.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'grading',
        name: 'Grading',
        component: () => import('../views/Grading.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'grading/:taskId',
        name: 'GradingWithId',
        component: () => import('../views/Grading.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'review',
        name: 'ReviewDefault',
        component: () => import('../views/Review.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'review/:taskId',
        name: 'Review',
        component: () => import('../views/Review.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'tasks',
        name: 'Tasks',
        component: () => import('../views/Tasks.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'stats',
        name: 'Stats',
        component: () => import('../views/Stats.vue'),
        meta: { requiresAuth: true }
      },
      {
        path: 'profile',
        name: 'Profile',
        component: () => import('../views/Profile.vue'),
        meta: { requiresAuth: true }
      }
    ]
  }
];

const router = createRouter({
  history: createWebHistory(),
  routes
});

router.beforeEach((to, from, next) => {
  console.log('Router beforeEach:', {
    from: { path: from.path, name: from.name },
    to: { path: to.path, name: to.name },
    requiresAuth: to.meta.requiresAuth,
    hasToken: !!localStorage.getItem('token')
  });
  
  const token = localStorage.getItem('token');
  const requiresAuth = to.meta.requiresAuth;
  
  if (requiresAuth === true && !token) {
    console.log('Redirecting to /login (no token)');
    next('/login');
  } else if ((to.name === 'Login' || to.name === 'Register') && token) {
    console.log('Redirecting to /app (already logged in)');
    next('/app');
  } else {
    next();
  }
});

router.afterEach((to, from) => {
  console.log('Router afterEach:', {
    from: { path: from.path, name: from.name },
    to: { path: to.path, name: to.name }
  });
});

export default router;