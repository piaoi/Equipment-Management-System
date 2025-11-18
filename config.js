/**
 * API配置文件
 * 根据部署环境自动检测API基础URL
 */

// 自动检测API基础URL
function getApiBaseUrl() {
    // 如果是通过http/https访问，使用当前域名和端口
    if (window.location.protocol.startsWith('http')) {
        const port = window.location.port || (window.location.protocol === 'https:' ? '443' : '80');
        
        // 如果是通过5000端口访问的（直接访问Flask），使用当前地址
        if (port === '5000') {
            return `${window.location.protocol}//${window.location.hostname}:5000`;
        }
        
        // 如果是通过其他端口访问（如nginx代理），尝试连接5000端口
        // 但首选使用相对路径（如果配置了代理）
        return `${window.location.protocol}//${window.location.hostname}:5000`;
    }
    
    // 如果是file://协议（本地打开），使用默认配置
    return 'http://127.0.0.1:5000';
}

// 导出API基础URL
const API_BASE_URL = getApiBaseUrl();

// 也可以手动指定（取消下面的注释并修改IP）
// const API_BASE_URL = 'http://192.168.20.9:5000';

console.log('API基础URL:', API_BASE_URL);
