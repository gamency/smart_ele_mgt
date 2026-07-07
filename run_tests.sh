#!/bin/bash

# 电费管理系统 - 测试运行脚本
# 用法: ./run_tests.sh [选项]

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 函数定义
print_header() {
    echo -e "${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_info() {
    echo -e "${YELLOW}ℹ️  $1${NC}"
}

# 检查Python环境
check_python() {
    if ! command -v python3 &> /dev/null; then
        print_error "Python3未安装"
        exit 1
    fi
    
    PYTHON_VERSION=$(python3 --version | cut -d' ' -f2)
    print_success "Python版本: $PYTHON_VERSION"
}

# 检查依赖
check_dependencies() {
    print_header "检查依赖"
    
    # 检查pytest
    if ! python3 -c "import pytest" &> /dev/null; then
        print_info "安装pytest..."
        pip install pytest pytest-cov
    else
        print_success "pytest已安装"
    fi
    
    # 检查Flask
    if ! python3 -c "import flask" &> /dev/null; then
        print_error "Flask未安装"
        exit 1
    else
        print_success "Flask已安装"
    fi
    
    # 检查SQLAlchemy
    if ! python3 -c "import sqlalchemy" &> /dev/null; then
        print_error "SQLAlchemy未安装"
        exit 1
    else
        print_success "SQLAlchemy已安装"
    fi
}

# 运行单元测试
run_unit_tests() {
    print_header "运行单元测试"
    
    pytest tests/ -m "unit or calc or model" -v --cov=. --cov-report=term-missing
    
    if [ $? -eq 0 ]; then
        print_success "单元测试通过"
    else
        print_error "单元测试失败"
        exit 1
    fi
}

# 运行集成测试
run_integration_tests() {
    print_header "运行集成测试"
    
    pytest tests/ -m integration -v
    
    if [ $? -eq 0 ]; then
        print_success "集成测试通过"
    else
        print_error "集成测试失败"
        exit 1
    fi
}

# 运行路由测试
run_route_tests() {
    print_header "运行路由测试"
    
    pytest tests/ -m route -v
    
    if [ $? -eq 0 ]; then
        print_success "路由测试通过"
    else
        print_error "路由测试失败"
        exit 1
    fi
}

# 运行房东功能测试
run_landlord_tests() {
    print_header "运行房东功能测试"
    
    pytest tests/ -m landlord -v
    
    if [ $? -eq 0 ]; then
        print_success "房东功能测试通过"
    else
        print_error "房东功能测试失败"
        exit 1
    fi
}

# 运行所有测试
run_all_tests() {
    print_header "运行所有测试"
    
    pytest tests/ -v --cov=. --cov-report=html --cov-report=xml
    
    if [ $? -eq 0 ]; then
        print_success "所有测试通过"
    else
        print_error "测试失败"
        exit 1
    fi
}

# 生成测试报告
generate_reports() {
    print_header "生成测试报告"
    
    # 生成HTML覆盖率报告
    pytest --cov=. --cov-report=html --cov-report=term-missing tests/ --tb=no -q
    
    if [ -d "htmlcov" ]; then
        print_success "HTML覆盖率报告已生成: htmlcov/index.html"
    else
        print_error "HTML覆盖率报告生成失败"
    fi
    
    # 生成XML覆盖率报告（用于CI/CD）
    pytest --cov=. --cov-report=xml tests/ --tb=no -q
    
    if [ -f "coverage.xml" ]; then
        print_success "XML覆盖率报告已生成: coverage.xml"
    else
        print_error "XML覆盖率报告生成失败"
    fi
    
    # 生成测试摘要
    print_header "测试摘要"
    pytest tests/ -q --tb=no | tail -5
}

# 清理测试环境
cleanup() {
    print_header "清理测试环境"
    
    # 删除临时文件
    rm -f test.db
    rm -rf __pycache__
    rm -rf tests/__pycache__
    rm -rf .pytest_cache
    
    print_success "清理完成"
}

# 显示帮助
show_help() {
    echo "电费管理系统 - 测试运行脚本"
    echo ""
    echo "用法: $0 [选项]"
    echo ""
    echo "选项:"
    echo "  all             运行所有测试（默认）"
    echo "  unit            运行单元测试"
    echo "  integration     运行集成测试"
    echo "  route           运行路由测试"
    echo "  landlord        运行房东功能测试"
    echo "  report          生成测试报告"
    echo "  clean           清理测试环境"
    echo "  help            显示此帮助信息"
    echo ""
    echo "示例:"
    echo "  $0 unit         运行单元测试"
    echo "  $0 all          运行所有测试并生成报告"
    echo "  $0 clean        清理测试环境"
}

# 主函数
main() {
    ACTION=${1:-all}
    
    case $ACTION in
        unit)
            check_python
            check_dependencies
            run_unit_tests
            ;;
        integration)
            check_python
            check_dependencies
            run_integration_tests
            ;;
        route)
            check_python
            check_dependencies
            run_route_tests
            ;;
        landlord)
            check_python
            check_dependencies
            run_landlord_tests
            ;;
        all)
            check_python
            check_dependencies
            run_unit_tests
            run_integration_tests
            run_route_tests
            run_landlord_tests
            generate_reports
            ;;
        report)
            generate_reports
            ;;
        clean)
            cleanup
            ;;
        help|--help|-h)
            show_help
            ;;
        *)
            print_error "未知选项: $ACTION"
            show_help
            exit 1
            ;;
    esac
}

# 执行主函数
main "$@"