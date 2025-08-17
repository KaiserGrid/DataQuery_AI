#!/usr/bin/env python3
"""
Enhanced Model Downloader for DataQuery AI
Downloads optimized, fine-tuned models for NL2SQL conversion
"""

import os
import sys
from pathlib import Path
from transformers import (
    AutoTokenizer, 
    AutoModelForSeq2SeqLM,
    T5ForConditionalGeneration,
    T5Tokenizer
)
import torch

def download_model(model_name, local_path, model_type="auto"):
    """Download and save a model locally"""
    print(f"📥 Downloading {model_name}...")
    
    try:
        # Create directory
        Path(local_path).mkdir(exist_ok=True)
        
        if model_type == "t5":
            # Use T5-specific classes for better performance
            tokenizer = T5Tokenizer.from_pretrained(model_name)
            model = T5ForConditionalGeneration.from_pretrained(model_name)
        else:
            # Use auto classes for other models
            tokenizer = AutoTokenizer.from_pretrained(model_name)
            model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
        
        # Save model and tokenizer
        model.save_pretrained(local_path)
        tokenizer.save_pretrained(local_path)
        
        print(f"✅ Model saved to {local_path}")
        
        # Get model size info
        model_size = sum(p.numel() for p in model.parameters())
        print(f"📊 Model parameters: {model_size:,}")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to download {model_name}: {str(e)}")
        return False

def main():
    """Download recommended models for DataQuery AI"""
    print("🤖 DataQuery AI - Enhanced Model Downloader")
    print("=" * 50)
    
    models_to_download = [
        {
            "name": "NumbersStation/nsql-llama-2-7B",
            "local_path": "./models/nsql_llama2_7b",
            "description": "High-quality NL2SQL model (large)",
            "type": "auto",
            "skip": True  # Too large for most setups
        },
        {
            "name": "juierror/text-to-sql-with-table-schema",
            "local_path": "./models/text2sql_schema",
            "description": "Optimized for schema-aware SQL generation",
            "type": "auto"
        },
        {
            "name": "gaussalgo/T5-LM-Large-text2sql-spider",
            "local_path": "./models/t5_large_spider",
            "description": "T5-Large fine-tuned on Spider dataset",
            "type": "t5"
        },
        {
            "name": "mrm8488/t5-base-finetuned-wikiSQL",
            "local_path": "./models/t5_base_wikisql",
            "description": "T5-Base fine-tuned on WikiSQL (lightweight)",
            "type": "t5"
        },
        {
            "name": "Shritama/t5-small-finetuned-nl2sql",
            "local_path": "./models/t5_small_nl2sql",
            "description": "T5-Small fine-tuned for NL2SQL (very lightweight)",
            "type": "t5"
        }
    ]
    
    print("Available models:")
    for i, model in enumerate(models_to_download):
        if model.get("skip"):
            continue
        print(f"{i+1}. {model['name']}")
        print(f"   Description: {model['description']}")
        print(f"   Local path: {model['local_path']}")
        print()
    
    # Download recommended lightweight models
    recommended = [
        models_to_download[4],  # T5-Small (very lightweight)
        models_to_download[3],  # T5-Base (good balance)
    ]
    
    print("📦 Downloading recommended models...")
    
    for model_config in recommended:
        if model_config.get("skip"):
            continue
            
        print(f"\n🔄 Processing: {model_config['name']}")
        success = download_model(
            model_config["name"],
            model_config["local_path"],
            model_config["type"]
        )
        
        if not success:
            print(f"⚠️  Skipping {model_config['name']} due to error")
    
    print("\n✅ Model download process completed!")
    print("\n💡 Next steps:")
    print("1. Update backend/ai_engine.py to use the downloaded models")
    print("2. Test the enhanced NL2SQL functionality")
    print("3. Restart the backend server")

if __name__ == "__main__":
    # Check if transformers is installed
    try:
        import transformers
        print(f"🔧 Using transformers version: {transformers.__version__}")
    except ImportError:
        print("❌ transformers library not found!")
        print("💡 Install with: pip install transformers torch")
        sys.exit(1)
    
    main()