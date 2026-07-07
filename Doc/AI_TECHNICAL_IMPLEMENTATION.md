# AI辅助功能 - 技术实现方案

## 🏗️ 技术架构总览

### 分层架构设计
```
┌─────────────────────────────────────────┐
│           表现层 (Presentation)         │
│  ┌─────────────────────────────────┐  │
│  │  语音/文字/图片交互界面        │  │
│  │  • 语音识别与合成              │  │
│  │  • 聊天机器人界面              │  │
│  │  • 图片识别界面                │  │
│  └─────────────────────────────────┘  │
├─────────────────────────────────────────┤
│           AI服务层 (AI Services)        │
│  ┌─────────────────────────────────┐  │
│  │  NLP引擎                       │  │
│  │  • 意图识别                    │  │
│  │  • 实体提取                    │  │
│  │  • 对话管理                    │  │
│  ├─────────────────────────────────┤  │
│  │  机器学习模型                  │  │
│  │  • 租金预测                    │  │
│  │  • 信用评分                    │  │
│  │  • 推荐系统                    │  │
│  ├─────────────────────────────────┤  │
│  │  计算机视觉                    │  │
│  │  • 证件识别                    │  │
│  │  • 图片分析                    │  │
│  │  • 视频处理                    │  │
│  └─────────────────────────────────┘  │
├─────────────────────────────────────────┤
│          业务逻辑层 (Business Logic)    │
│  ┌─────────────────────────────────┐  │
│  │  AI任务执行器                  │  │
│  │  • 数据库操作                  │  │
│  │  • 业务规则处理                │  │
│  │  • 第三方服务调用              │  │
│  └─────────────────────────────────┘  │
├─────────────────────────────────────────┤
│          数据层 (Data Layer)            │
│  ┌─────────────────────────────────┐  │
│  │  现有数据库 + AI数据           │  │
│  │  • SQLite数据库                │  │
│  │  • 向量数据库 (可选)           │  │
│  │  • 模型存储                    │  │
│  └─────────────────────────────────┘  │
└─────────────────────────────────────────┘
```

## 🎤 语音交互实现方案

### 1. 语音识别 (Speech-to-Text)

#### 方案选择
```
方案1：浏览器原生API（推荐）
  优点：免费、无需服务器、隐私好
  缺点：仅限Chrome/Edge、准确率一般
  
方案2：腾讯云/阿里云API
  优点：准确率高、支持方言
  缺点：收费、需要网络
  
方案3：本地模型（Vosk）
  优点：完全离线、隐私最好
  缺点：资源占用、模型较大
```

#### 实现代码
```python
# 前端 - 语音识别组件
class VoiceRecorder:
    def __init__(self):
        self.recognition = None
        if 'webkitSpeechRecognition' in window:
            self.recognition = new webkitSpeechRecognition()
            self.setup_recognition()
            
    def setup_recognition(self):
        self.recognition.continuous = False
        self.recognition.interimResults = False
        self.recognition.lang = 'zh-CN'
        
        self.recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript
            this.on_transcript(transcript)
        }
        
        self.recognition.onerror = (event) => {
            console.error('语音识别错误:', event.error)
        }
        
    def start_recording(self):
        if this.recognition:
            this.recognition.start()
            
    def stop_recording(self):
        if this.recognition:
            this.recognition.stop()
            
    def on_transcript(self, text):
        # 发送到后端处理
        fetch('/api/ai/process-voice', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({text: text})
        })
        .then(response => response.json())
        .then(data => this.handle_response(data))
```

```python
# 后端 - 语音处理路由
from flask import Blueprint, request, jsonify
import re

ai_bp = Blueprint('ai', __name__)

@ai_bp.route('/process-voice', methods=['POST'])
def process_voice():
    data = request.json
    text = data.get('text', '')
    
    # 1. 文本清洗
    cleaned_text = clean_text(text)
    
    # 2. 意图识别
    intent = detect_intent(cleaned_text)
    
    # 3. 实体提取
    entities = extract_entities(cleaned_text)
    
    # 4. 执行操作
    result = execute_intent(intent, entities)
    
    # 5. 生成回复
    response = generate_response(intent, result)
    
    return jsonify({
        'success': True,
        'text': response['text'],
        'action': response.get('action'),
        'data': response.get('data')
    })

def clean_text(text):
    """清洗文本"""
    # 去除标点
    text = re.sub(r'[^\w\s]', '', text)
    # 去除多余空格
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def detect_intent(text):
    """意图识别（规则引擎）"""
    text_lower = text.lower()
    
    # 租金相关意图
    if any(word in text_lower for word in ['租金', '房租', '收租', '交租']):
        if '多少' in text_lower or '收了多少' in text_lower:
            return 'query_rent_amount'
        elif '谁没交' in text_lower or '欠租' in text_lower:
            return 'query_unpaid_rent'
        elif '提醒' in text_lower:
            return 'remind_rent'
            
    # 房屋相关意图
    elif any(word in text_lower for word in ['房子', '房源', '房屋']):
        if '空着' in text_lower or '空闲' in text_lower:
            return 'query_vacant_houses'
        elif '新增' in text_lower or '添加' in text_lower:
            return 'add_house'
            
    # 租客相关意图
    elif any(word in text_lower for word in ['租客', '房客', '住户']):
        if '谁住' in text_lower:
            return 'query_tenant_by_house'
        elif '新增' in text_lower or '添加' in text_lower:
            return 'add_tenant'
            
    # 合同相关意图
    elif any(word in text_lower for word in ['合同', '合约']):
        if '到期' in text_lower:
            return 'query_expiring_contracts'
        elif '新增' in text_lower:
            return 'add_contract'
            
    # 维修相关意图
    elif any(word in text_lower for word in ['维修', '修理', '坏了']):
        return 'add_repair'
        
    # 报表相关意图
    elif any(word in text_lower for word in ['报表', '统计', '收入', '支出']):
        return 'generate_report'
        
    return 'unknown'

def extract_entities(text):
    """实体提取（正则表达式）"""
    entities = {}
    
    # 提取金额
    amount_pattern = r'(\d+(?:\.\d+)?)\s*(?:元|块|块钱)'
    amounts = re.findall(amount_pattern, text)
    if amounts:
        entities['amount'] = float(amounts[0])
        
    # 提取房号
    house_pattern = r'([东西南北]街\d+号\d+)'
    houses = re.findall(house_pattern, text)
    if houses:
        entities['house_code'] = houses[0]
        
    # 提取姓名
    name_pattern = r'(张|王|李|赵|刘|陈|杨|黄|周|吴)[\u4e00-\u9fa5]{1,2}'
    names = re.findall(name_pattern, text)
    if names:
        entities['name'] = names[0]
        
    # 提取日期
    date_pattern = r'(今天|明天|后天|昨天|这个月|下个月|(\d+)月(\d+)号)'
    dates = re.findall(date_pattern, text)
    if dates:
        entities['date'] = dates[0][0]
        
    return entities
```

### 2. 语音合成 (Text-to-Speech)

#### 实现代码
```python
# 前端 - 语音播报
class VoiceSpeaker:
    def __init__(self):
        this.synth = window.speechSynthesis
        
    def speak(self, text, options={}):
        if !this.synth:
            console.warn('浏览器不支持语音合成')
            return
            
        const utterance = new SpeechSynthesisUtterance(text)
        
        # 配置参数
        utterance.lang = options.lang || 'zh-CN'
        utterance.rate = options.rate || 1.0
        utterance.pitch = options.pitch || 1.0
        utterance.volume = options.volume || 1.0
        
        # 事件监听
        utterance.onstart = () => {
            console.log('开始播报:', text)
        }
        
        utterance.onend = () => {
            console.log('播报结束')
            if options.onEnd:
                options.onEnd()
        }
        
        utterance.onerror = (event) => {
            console.error('播报错误:', event.error)
        }
        
        this.synth.speak(utterance)
        
    def stop(self):
        if this.synth.speaking:
            this.synth.cancel()
```

## 🤖 NLP引擎实现

### 1. 规则引擎 + 机器学习混合

```python
# NLP引擎核心
class NLEngine:
    def __init__(self):
        # 规则库
        self.rules = self.load_rules()
        # 机器学习模型（可选）
        self.ml_model = self.load_ml_model()
        
    def process(self, text, context=None):
        # 1. 预处理
        cleaned = self.preprocess(text)
        
        # 2. 规则匹配（优先）
        rule_result = self.match_rules(cleaned, context)
        if rule_result and rule_result['confidence'] > 0.8:
            return rule_result
            
        # 3. 机器学习匹配（备用）
        ml_result = self.predict_ml(cleaned, context)
        return ml_result
        
    def load_rules(self):
        """加载规则库"""
        return {
            'query_rent': {
                'patterns': [
                    '租金.*多少',
                    '收.*租金',
                    '房租.*情况',
                    '这个月.*收入'
                ],
                'action': 'query_rent',
                'response_template': '本月已收租金{paid}元，还有{unpaid}元待收'
            },
            'add_house': {
                'patterns': [
                    '新增.*房子',
                    '添加.*房源',
                    '有.*新房',
                    '出租.*房屋'
                ],
                'action': 'add_house',
                'required_entities': ['house_code', 'rent_price'],
                'response_template': '正在添加房屋{house_code}，租金{rent_price}元'
            },
            # ... 更多规则
        }
        
    def match_rules(self, text, context):
        """规则匹配"""
        for rule_name, rule in self.rules.items():
            for pattern in rule['patterns']:
                if re.search(pattern, text):
                    # 提取实体
                    entities = self.extract_entities_by_rule(text, rule)
                    
                    # 检查必填实体
                    if self.check_required_entities(entities, rule):
                        return {
                            'intent': rule_name,
                            'entities': entities,
                            'confidence': 0.9,
                            'rule_matched': True
                        }
        return None
        
    def extract_entities_by_rule(self, text, rule):
        """根据规则提取实体"""
        entities = {}
        
        # 提取金额
        if 'rent_price' in rule.get('required_entities', []):
            match = re.search(r'(\d+)\s*(?:元|块钱)', text)
            if match:
                entities['rent_price'] = float(match.group(1))
                
        # 提取房号
        if 'house_code' in rule.get('required_entities', []):
            match = re.search(r'([东西南北]街\d+号\d+)', text)
            if match:
                entities['house_code'] = match.group(1)
                
        # 提取姓名
        if 'tenant_name' in rule.get('required_entities', []):
            match = re.search(r'(张|王|李|赵|刘)[\u4e00-\u9fa5]{1,2}', text)
            if match:
                entities['tenant_name'] = match.group(1)
                
        return entities
```

### 2. 上下文管理

```python
class ConversationContext:
    def __init__(self, user_id):
        self.user_id = user_id
        self.context_stack = []
        self.history = []
        
    def push(self, intent, entities):
        """添加上下文"""
        self.context_stack.append({
            'intent': intent,
            'entities': entities,
            'timestamp': datetime.now()
        })
        # 保持最近10个上下文
        if len(self.context_stack) > 10:
            self.context_stack.pop(0)
            
    def get_current(self):
        """获取当前上下文"""
        if self.context_stack:
            return self.context_stack[-1]
        return None
        
    def get_previous(self, steps=1):
        """获取前几步的上下文"""
        if len(self.context_stack) >= steps:
            return self.context_stack[-steps]
        return None
        
    def is_follow_up(self, current_intent):
        """判断是否是后续对话"""
        previous = self.get_previous()
        if not previous:
            return False
            
        # 定义后续关系
        follow_up_map = {
            'add_house': ['set_rent', 'add_tenant', 'add_contract'],
            'add_tenant': ['add_contract', 'set_deposit'],
            'query_rent': ['remind_rent', 'generate_report']
        }
        
        previous_intent = previous['intent']
        return current_intent in follow_up_map.get(previous_intent, [])
```

## 📸 图片识别实现

### 1. 身份证识别

```python
# 使用百度OCR API（示例）
import requests
import base64

class IDCardRecognizer:
    def __init__(self, api_key, secret_key):
        self.api_key = api_key
        self.secret_key = secret_key
        self.token = self.get_access_token()
        
    def get_access_token(self):
        """获取访问令牌"""
        url = "https://aip.baidubce.com/oauth/2.0/token"
        params = {
            'grant_type': 'client_credentials',
            'client_id': self.api_key,
            'client_secret': self.secret_key
        }
        response = requests.post(url, params=params)
        return response.json().get('access_token')
        
    def recognize(self, image_path):
        """识别身份证"""
        url = "https://aip.baidubce.com/rest/2.0/ocr/v1/idcard"
        
        with open(image_path, 'rb') as f:
            image_data = base64.b64encode(f.read()).decode()
            
        params = {
            'id_card_side': 'front',  # front:正面, back:反面
            'image': image_data
        }
        
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        response = requests.post(
            f"{url}?access_token={self.token}",
            data=params,
            headers=headers
        )
        
        result = response.json()
        
        if 'words_result' in result:
            return self.parse_idcard_result(result['words_result'])
        else:
            raise Exception(f"识别失败: {result}")
            
    def parse_idcard_result(self, words_result):
        """解析识别结果"""
        data = {}
        
        # 提取姓名
        if '姓名' in words_result:
            data['name'] = words_result['姓名']['words']
            
        # 提取身份证号
        if '公民身份号码' in words_result:
            data['id_card'] = words_result['公民身份号码']['words']
            
        # 提取性别
        if '性别' in words_result:
            data['gender'] = words_result['性别']['words']
            
        # 提取民族
        if '民族' in words_result:
            data['ethnicity'] = words_result['民族']['words']
            
        # 提取出生日期
        if '出生' in words_result:
            data['birth_date'] = words_result['出生']['words']
            
        # 提取地址
        if '住址' in words_result:
            data['address'] = words_result['住址']['words']
            
        return data
```

### 2. 本地轻量级识别（可选）

```python
# 使用Tesseract OCR（本地）
import pytesseract
from PIL import Image
import cv2

class LocalOCR:
    def __init__(self, tesseract_path=None):
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
            
    def preprocess_image(self, image_path):
        """图像预处理"""
        # 读取图片
        img = cv2.imread(image_path)
        
        # 灰度化
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # 二值化
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        # 去噪
        denoised = cv2.medianBlur(binary, 3)
        
        return denoised
        
    def recognize_text(self, image_path, lang='chi_sim'):
        """识别文本"""
        # 预处理
        processed = self.preprocess_image(image_path)
        
        # OCR识别
        text = pytesseract.image_to_string(
            processed,
            lang=lang,
            config='--psm 6'
        )
        
        return text
        
    def extract_idcard_info(self, text):
        """从文本提取身份证信息"""
        info = {}
        
        # 使用正则表达式提取
        import re
        
        # 提取姓名
        name_match = re.search(r'姓名[\s：:]*([\u4e00-\u9fa5]{2,4})', text)
        if name_match:
            info['name'] = name_match.group(1)
            
        # 提取身份证号
        id_match = re.search(r'公民身份号码[\s：:]*(\d{17}[\dXx])', text)
        if id_match:
            info['id_card'] = id_match.group(1)
            
        return info
```

## 📊 机器学习模型实现

### 1. 租金预测模型

```python
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import StandardScaler
import joblib
import os

class RentPredictor:
    def __init__(self, model_path='models/rent_predictor.pkl'):
        self.model_path = model_path
        self.model = None
        self.scaler = StandardScaler()
        
        if os.path.exists(model_path):
            self.load_model()
        else:
            self.initialize_model()
            
    def initialize_model(self):
        """初始化模型"""
        self.model = LinearRegression()
        
        # 初始训练数据（可以后续更新）
        X_train = np.array([
            [25, 7, 2, 6, 800],   # 面积,位置,装修,设施,市场价
            [30, 8, 3, 7, 900],
            [20, 6, 1, 5, 700],
            [35, 9, 3, 8, 1000],
            [28, 7, 2, 6, 850]
        ])
        
        y_train = np.array([800, 950, 650, 1100, 850])
        
        # 标准化
        X_train_scaled = self.scaler.fit_transform(X_train)
        
        # 训练
        self.model.fit(X_train_scaled, y_train)
        
        # 保存模型
        self.save_model()
        
    def predict(self, features):
        """
        预测租金
        features: [面积, 位置评分(1-10), 装修等级(1-3), 设施评分(1-10), 市场均价]
        """
        # 转换为numpy数组
        X = np.array([features])
        
        # 标准化
        X_scaled = self.scaler.transform(X)
        
        # 预测
        prediction = self.model.predict(X_scaled)[0]
        
        # 置信区间（简单实现）
        confidence = 0.8  # 可以根据模型性能调整
        
        return {
            'predicted_rent': round(prediction),
            'confidence': confidence,
            'suggested_min': round(prediction * 0.9),
            'suggested_max': round(prediction * 1.1),
            'features_used': features
        }
        
    def update_model(self, X_new, y_new):
        """在线更新模型"""
        # 加载现有数据
        X_train = self.model.X_train_ if hasattr(self.model, 'X_train_') else []
        y_train = self.model.y_train_ if hasattr(self.model, 'y_train_') else []
        
        # 添加新数据
        X_train = np.vstack([X_train, X_new])
        y_train = np.append(y_train, y_new)
        
        # 重新训练
        X_train_scaled = self.scaler.fit_transform(X_train)
        self.model.fit(X_train_scaled, y_train)
        
        # 保存
        self.save_model()
        
    def save_model(self):
        """保存模型"""
        model_data = {
            'model': self.model,
            'scaler': self.scaler
        }
        joblib.dump(model_data, self.model_path)
        
    def load_model(self):
        """加载模型"""
        model_data = joblib.load(self.model_path)
        self.model = model_data['model']
        self.scaler = model_data['scaler']
```

### 2. 租客信用评分模型

```python
from sklearn.ensemble import RandomForestClassifier
import pandas as pd

class TenantCreditScorer:
    def __init__(self):
        self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        self.feature_names = [
            'payment_history_score',
            'contract_completion_rate',
            'property_damage_count',
            'complaint_count',
            'recommendation_count',
            'income_stability'
        ]
        
    def prepare_features(self, tenant_data):
        """准备特征数据"""
        features = []
        
        # 缴费历史评分 (0-10)
        payment_score = self.calculate_payment_score(tenant_data['payment_records'])
        features.append(payment_score)
        
        # 合同完成率 (0-1)
        completion_rate = tenant_data.get('contract_completion_rate', 1.0)
        features.append(completion_rate)
        
        # 房屋损坏次数
        damage_count = tenant_data.get('property_damage_count', 0)
        features.append(min(damage_count, 10))  # 限制最大值
        
        # 投诉次数
        complaint_count = tenant_data.get('complaint_count', 0)
        features.append(min(complaint_count, 10))
        
        # 推荐次数
        recommendation_count = tenant_data.get('recommendation_count', 0)
        features.append(min(recommendation_count, 10))
        
        # 收入稳定性 (1-10)
        income_stability = tenant_data.get('income_stability', 5)
        features.append(income_stability)
        
        return features
        
    def calculate_payment_score(self, payment_records):
        """计算缴费评分"""
        if not payment_records:
            return 5  # 默认值
            
        on_time_count = sum(1 for record in payment_records 
                           if record.get('is_on_time', False))
        total_count = len(payment_records)
        
        if total_count == 0:
            return 5
            
        on_time_rate = on_time_count / total_count
        
        # 转换为0-10分
        score = on_time_rate * 10
        return round(score, 1)
        
    def predict_credit_level(self, tenant_data):
        """预测信用等级"""
        # 准备特征
        features = self.prepare_features(tenant_data)
        X = pd.DataFrame([features], columns=self.feature_names)
        
        # 预测概率
        probabilities = self.model.predict_proba(X)[0]
        
        # 信用等级 (1-5)
        credit_level = np.argmax(probabilities) + 1
        confidence = probabilities[credit_level - 1]
        
        # 解释
        level_descriptions = {
            1: '信用极差',
            2: '信用较差',
            3: '信用一般',
            4: '信用良好',
            5: '信用优秀'
        }
        
        suggestions = {
            1: '不建议租赁，如需租赁需增加押金和担保',
            2: '谨慎租赁，建议增加押金',
            3: '正常租赁，标准押金',
            4: '优质租客，可考虑给予优惠',
            5: '优先考虑，可给予租金优惠'
        }
        
        return {
            'credit_level': credit_level,
            'confidence': round(confidence, 2),
            'description': level_descriptions.get(credit_level, '未知'),
            'suggestion': suggestions.get(credit_level, ''),
            'feature_scores': dict(zip(self.feature_names, features))
        }
```

## 🔄 与现有系统集成

### 1. 路由扩展

```python
# ai_routes.py
from flask import Blueprint, request, jsonify, current_app
from models import db, House, Tenant, Contract, Transaction
from datetime import datetime

ai_bp = Blueprint('ai', __name__, url_prefix='/api/ai')

@ai_bp.route('/process-query', methods=['POST'])
def process_query():
    """处理AI查询"""
    data = request.json
    query = data.get('query', '')
    user_id = data.get('user_id', 1)  # 暂时使用默认用户
    
    # 初始化NLP引擎
    nlp_engine = current_app.config.get('nlp_engine')
    if not nlp_engine:
        return jsonify({'error': 'NLP引擎未初始化'}), 500
        
    # 处理查询
    result = nlp_engine.process(query)
    
    if not result or result['intent'] == 'unknown':
        return jsonify({
            'success': False,
            'response': '抱歉，我没听懂您的意思。请尝试说"查租金"或"看空房"等指令。'
        })
        
    # 执行意图
    response = execute_intent(result['intent'], result['entities'], user_id)
    
    return jsonify({
        'success': True,
        'intent': result['intent'],
        'response': response['text'],
        'data': response.get('data'),
        'actions': response.get('actions', [])
    })

def execute_intent(intent, entities, user_id):
    """执行意图对应的操作"""
    
    if intent == 'query_rent_amount':
        return query_rent_amount(user_id)
        
    elif intent == 'query_vacant_houses':
        return query_vacant_houses(user_id)
        
    elif intent == 'add_house':
        return add_house(entities, user_id)
        
    elif intent == 'add_tenant':
        return add_tenant(entities, user_id)
        
    elif intent == 'query_expiring_contracts':
        return query_expiring_contracts(user_id)
        
    elif intent == 'generate_report':
        return generate_monthly_report(user_id)
        
    else:
        return {'text': '功能开发中，敬请期待'}

def query_rent_amount(user_id):
    """查询租金收入"""
    current_month = datetime.now().strftime('%Y-%m')
    
    # 查询已收租金
    paid_transactions = Transaction.query.filter(
        Transaction.type == '租金',
        Transaction.status == '已支付',
        Transaction.due_date.like(f'{current_month}%'),
        Transaction.user_id == user_id
    ).all()
    
    paid_amount = sum(t.amount for t in paid_transactions)
    
    # 查询待收租金
    unpaid_transactions = Transaction.query.filter(
        Transaction.type == '租金',
        Transaction.status == '待支付',
        Transaction.due_date.like(f'{current_month}%'),
        Transaction.user_id == user_id
    ).all()
    
    unpaid_amount = sum(t.amount for t in unpaid_transactions)
    
    return {
        'text': f'本月已收租金{paid_amount}元，还有{unpaid_amount}元待收。',
        'data': {
            'paid_amount': paid_amount,
            'unpaid_amount': unpaid_amount,
            'paid_count': len(paid_transactions),
            'unpaid_count': len(unpaid_transactions)
        }
    }

def query_vacant_houses(user_id):
    """查询空置房屋"""
    vacant_houses = House.query.filter(
        House.status == '空闲',
        House.user_id == user_id
    ).all()
    
    if not vacant_houses:
        return {'text': '目前没有空置房屋。'}
    
    house_list = []
    for house in vacant_houses:
        house_list.append(f'{house.code} - {house.rent_price}元/月')
    
    houses_text = '、'.join(house_list)
    
    return {
        'text': f'目前有{len(vacant_houses)}套空置房屋：{houses_text}。',
        'data': [{
            'id': h.id,
            'code': h.code,
            'rent_price': h.rent_price,
            'area': h.area
        } for h in vacant_houses]
    }

def add_house(entities, user_id):
    """添加房屋"""
    house_code = entities.get('house_code')
    rent_price = entities.get('rent_price')
    
    if not house_code or not rent_price:
        return {'text': '请提供房屋编号和租金，例如"东街1号101，租金800元"。'}
    
    # 检查是否已存在
    existing = House.query.filter_by(code=house_code, user_id=user_id).first()
    if existing:
        return {'text': f'房屋{house_code}已存在，当前租金{existing.rent_price}元。'}
    
    # 创建新房屋
    new_house = House(
        code=house_code,
        rent_price=rent_price,
        status='空闲',
        user_id=user_id,
        created_at=datetime.now()
    )
    
    db.session.add(new_house)
    db.session.commit()
    
    return {
        'text': f'已成功添加房屋{house_code}，租金{rent_price}元/月。',
        'data': {
            'id': new_house.id,
            'code': new_house.code,
            'rent_price': new_house.rent_price
        },
        'actions': [{
            'type': 'suggest_next',
            'text': '是否要添加租客信息？'
        }]
    }
```

### 2. 应用初始化

```python
# app.py 扩展
from ai_routes import ai_bp
from nlp_engine import NLEngine

def create_app():
    app = Flask(__name__)
    
    # 现有配置...
    
    # 初始化AI组件
    @app.before_first_request
    def init_ai_components():
        # 初始化NLP引擎
        nlp_engine = NLEngine()
        app.config['nlp_engine'] = nlp_engine
        
        # 初始化租金预测模型
        rent_predictor = RentPredictor()
        app.config['rent_predictor'] = rent_predictor
        
        # 初始化信用评分模型
        credit_scorer = TenantCreditScorer()
        app.config['credit_scorer'] = credit_scorer
    
    # 注册蓝图
    app.register_blueprint(ai_bp)
    
    return app
```

## 📱 前端集成

### 1. AI助手界面组件

```html
<!-- ai_assistant.html -->
<div class="ai-assistant">
    <!-- 语音按钮 -->
    <div class="voice-controls">
        <button id="voice-btn" class="btn-voice">
            <i class="icon-mic"></i>
            <span>语音助手</span>
        </button>
        <div id="voice-status" class="voice-status">点击说话</div>
    </div>
    
    <!-- 聊天界面 -->
    <div class="chat-container">
        <div class="chat-messages" id="chat-messages">
            <!-- 消息会动态添加 -->
        </div>
        
        <div class="chat-input">
            <input type="text" id="chat-input" placeholder="输入问题或指令...">
            <button id="send-btn">发送</button>
            <button id="voice-input-btn">
                <i class="icon-mic-small"></i>
            </button>
        </div>
    </div>
    
    <!-- 快捷指令 -->
    <div class="quick-commands">
        <button class="quick-cmd" data-cmd="查租金">查租金</button>
        <button class="quick-cmd" data-cmd="看空房">看空房</button>
        <button class="quick-cmd" data-cmd="收租提醒">收租提醒</button>
        <button class="quick-cmd" data-cmd="本月报表">本月报表</button>
    </div>
</div>
```

```javascript
// ai_assistant.js
class AIAssistant {
    constructor() {
        this.voiceRecorder = new VoiceRecorder();
        this.voiceSpeaker = new VoiceSpeaker();
        this.isListening = false;
        
        this.initEventListeners();
    }
    
    initEventListeners() {
        // 语音按钮
        document.getElementById('voice-btn').addEventListener('click', () => {
            this.toggleVoiceRecording();
        });
        
        // 发送按钮
        document.getElementById('send-btn').addEventListener('click', () => {
            this.sendTextMessage();
        });
        
        // 输入框回车
        document.getElementById('chat-input').addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                this.sendTextMessage();
            }
        });
        
        // 快捷指令
        document.querySelectorAll('.quick-cmd').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const cmd = e.target.dataset.cmd;
                this.sendCommand(cmd);
            });
        });
    }
    
    toggleVoiceRecording() {
        if (this.isListening) {
            this.voiceRecorder.stop_recording();
            this.isListening = false;
            document.getElementById('voice-status').textContent = '点击说话';
        } else {
            this.voiceRecorder.start_recording();
            this.isListening = true;
            document.getElementById('voice-status').textContent = '正在录音...';
        }
    }
    
    sendTextMessage() {
        const input = document.getElementById('chat-input');
        const text = input.value.trim();
        
        if (!text) return;
        
        // 添加用户消息
        this.addMessage('user', text);
        input.value = '';
        
        // 发送到后端
        this.processQuery(text);
    }
    
    sendCommand(cmd) {
        this.addMessage('user', cmd);
        this.processQuery(cmd);
    }
    
    async processQuery(text) {
        try {
            const response = await fetch('/api/ai/process-query', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({query: text})
            });
            
            const data = await response.json();
            
            if (data.success) {
                // 添加助手回复
                this.addMessage('assistant', data.response);
                
                // 语音播报
                this.voiceSpeaker.speak(data.response);
                
                // 如果有数据，显示图表等
                if (data.data) {
                    this.displayData(data.data);
                }
                
                // 如果有后续操作建议
                if (data.actions) {
                    this.showActions(data.actions);
                }
            } else {
                this.addMessage('assistant', data.response || '出错了，请重试');
            }
        } catch (error) {
            console.error('AI处理错误:', error);
            this.addMessage('assistant', '网络错误，请检查连接');
        }
    }
    
    addMessage(sender, text) {
        const messagesDiv = document.getElementById('chat-messages');
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${sender}`;
        messageDiv.textContent = text;
        
        messagesDiv.appendChild(messageDiv);
        messagesDiv.scrollTop = messagesDiv.scrollHeight;
    }
    
    displayData(data) {
        // 根据数据类型显示不同的可视化
        if (data.paid_amount !== undefined) {
            this.showRentChart(data);
        } else if (Array.isArray(data)) {
            this.showHouseList(data);
        }
    }
    
    showRentChart(data) {
        const chartHtml = `
            <div class="data-chart">
                <h4>本月租金情况</h4>
                <div class="chart-bar">
                    <div class="bar-paid" style="width: ${(data.paid_amount / (data.paid_amount + data.unpaid_amount)) * 100}%">
                        已收: ¥${data.paid_amount}
                    </div>
                    <div class="bar-unpaid" style="width: ${(data.unpaid_amount / (data.paid_amount + data.unpaid_amount)) * 100}%">
                        待收: ¥${data.unpaid_amount}
                    </div>
                </div>
                <p>已收${data.paid_count}笔，待收${data.unpaid_count}笔</p>
            </div>
        `;
        
        this.addMessage('assistant', chartHtml);
    }
    
    showHouseList(houses) {
        let listHtml = '<div class="house-list"><h4>空置房屋列表</h4><ul>';
        
        houses.forEach(house => {
            listHtml += `
                <li>
                    ${house.code} - ${house.area}㎡ - ¥${house.rent_price}/月
                    <button class="btn-small" onclick="rentHouse(${house.id})">出租</button>
                </li>
            `;
        });
        
        listHtml += '</ul></div>';
        this.addMessage('assistant', listHtml);
    }
    
    showActions(actions) {
        actions.forEach(action => {
            if (action.type === 'suggest_next') {
                const actionHtml = `
                    <div class="action-suggestion">
                        <p>${action.text}</p>
                        <button class="btn-action" onclick="assistant.handleAction('${action.type}')">
                            好的
                        </button>
                    </div>
                `;
                this.addMessage('assistant', actionHtml);
            }
        });
    }
}

// 初始化AI助手
document.addEventListener('DOMContentLoaded', () => {
    window.assistant = new AIAssistant();
});
```

## 🚀 部署方案

### 1. 本地部署（推荐开始阶段）
```
📁 项目结构
/mnt/ai-storage/eletric_statistics/
├── app.py                    # 主应用
├── ai_routes.py             # AI路由
├── nlp_engine.py            # NLP引擎
├── ml_models/               # 机器学习模型
│   ├── rent_predictor.pkl   # 租金预测模型
│   └── credit_scorer.pkl    # 信用评分模型
├── static/                  # 静态资源
│   └── js/ai_assistant.js   # AI前端脚本
└── templates/               # 模板
    └── ai_assistant.html    # AI助手界面
```

### 2. 依赖安装
```bash
# 基础依赖
pip install flask flask-sqlalchemy

# AI相关依赖
pip install scikit-learn pandas numpy  # 机器学习
pip install pytesseract pillow opencv-python  # 图片识别
pip install requests  # API调用

# 前端依赖（可选）
npm install --save speech-recognition text-to-speech
```

### 3. 配置说明
```python
# config.py - AI配置
class Config:
    # ... 现有配置
    
    # AI配置
    AI_ENABLED = True
    SPEECH_RECOGNITION_TYPE = 'browser'  # browser/cloud/local
    TTS_ENABLED = True
    
    # OCR配置（如果使用云端）
    BAIDU_OCR_API_KEY = ''
    BAIDU_OCR_SECRET_KEY = ''
    
    # 模型路径
    MODEL_DIR = 'ml_models'
```

### 4. 启动命令
```bash
# 启动应用（包含AI功能）
python app.py

# 访问地址
# http://localhost:5000
# AI助手地址：http://localhost:5000/ai
```

## 📈 性能优化

### 1. 缓存策略
```python
from functools import lru_cache

@lru_cache(maxsize=128)
def process_query_cached(query, user_id):
    """带缓存的查询处理"""
    return process_query(query, user_id)

# 使用缓存
result = process_query_cached(query_text, current_user.id)
```

### 2. 异步处理
```python
from concurrent.futures import ThreadPoolExecutor
import asyncio

executor = ThreadPoolExecutor(max_workers=4)

async def process_ai_request_async(query):
    """异步处理AI请求"""
    loop = asyncio.get_event_loop()
    
    # 将CPU密集型任务放到线程池
    result = await loop.run_in_executor(
        executor,
        process_query_sync,
        query
    )
    
    return result
```

### 3. 模型优化
```python
# 使用轻量级模型
from sklearn.linear_model import SGDClassifier

class LightweightModel:
    def __init__(self):
        # 使用SGD分类器，适合在线学习
        self.model = SGDClassifier(loss='log', max_iter=1000)
        
    def partial_fit(self, X, y):
        """增量学习"""
        self.model.partial_fit(X, y, classes=np.unique(y))
```

## 🔒 安全考虑

### 1. 输入验证
```python
def validate_ai_input(text):
    """验证AI输入"""
    if not text or len(text.strip()) == 0:
        raise ValueError('输入不能为空')
        
    if len(text) > 1000:
        raise ValueError('输入过长')
        
    # 检查敏感词
    sensitive_words = ['密码', '银行卡', '转账']
    for word in sensitive_words:
        if word in text:
            raise ValueError('输入包含敏感词')
            
    return True
```

### 2. 权限控制
```python
@ai_bp.route('/process-query', methods=['POST'])
@login_required
def process_query():
    """需要登录才能使用AI功能"""
    user_id = current_user.id
    # ... 处理逻辑
```

### 3. 数据脱敏
```python
def mask_sensitive_data(data):
    """脱敏显示数据"""
    if 'id_card' in data:
        data['id_card'] = data['id_card'][:6] + '********' + data['id_card'][-4:]
        
    if 'phone' in data:
        data['phone'] = data['phone'][:3] + '****' + data['phone'][-4:]
        
    return data
```

---

## 🎯 快速开始指南

### 第1步：安装依赖
```bash
cd /mnt/ai-storage/eletric_statistics
pip install -r requirements_ai.txt
```

### 第2步：配置AI模块
```python
# 在app.py中添加
from ai_routes import ai_bp
app.register_blueprint(ai_bp)
```

### 第3步：添加前端组件
```html
<!-- 在base.html中添加 -->
<div class="ai-assistant-floating">
    <button onclick="openAIAssistant()">
        <i class="icon-ai"></i> AI助手
    </button>
</div>
```

### 第4步：启动测试
```bash
python app.py
# 访问 http://localhost:5000/ai
```

### 第5步：使用示例
```
语音输入："小房管家，这个月收了多少租金？"
文字输入："查一下空着的房子"
图片输入：上传身份证照片自动识别
```

---

**技术实现总结**：这个方案基于现有Flask+SQLite技术栈，通过规则引擎实现基础的AI功能，逐步引入机器学习模型。优先实现语音交互和智能提醒，再逐步增加图片识别和预测分析功能。

**开发建议**：从简单的规则引擎开始，快速上线基础AI功能，收集用户反馈后逐步优化和扩展。先做有用的小功能，再做复杂的大功能。