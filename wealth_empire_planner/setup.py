"""Setup script for Wealth Empire Planner."""

from setuptools import setup, find_packages

setup(
    name="wealth-empire-planner",
    version="0.1.0",
    description="AI-powered investment agent system for FIRE wealth building",
    author="Wealth Empire",
    python_requires=">=3.11",
    packages=find_packages(),
    install_requires=[
        "pyyaml>=6.0",
        "pydantic>=2.0",
        "aiohttp>=3.9",
        "rich>=13.0",
        "click>=8.0",
        "pandas>=2.0",
    ],
    entry_points={
        "console_scripts": [
            "wealth-planner=main:cli",
        ],
    },
)
