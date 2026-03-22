import { createBrowserRouter } from 'react-router';
import { Layout } from './components/Layout';
import { 
  Dashboard, 
  Videos, 
  Libraries, 
  LibraryDetail, 
  Tasks, 
  Results, 
  Settings 
} from './pages';

export const router = createBrowserRouter([
  {
    path: '/',
    Component: Layout,
    children: [
      { index: true, Component: Dashboard },
      { path: 'videos', Component: Videos },
      { path: 'libraries', Component: Libraries },
      { path: 'libraries/:id', Component: LibraryDetail },
      { path: 'tasks', Component: Tasks },
      { path: 'results/:taskId', Component: Results },
      { path: 'settings', Component: Settings },
    ],
  },
]);