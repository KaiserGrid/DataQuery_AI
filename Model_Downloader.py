from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

model_name = "Shritama/t5-small-finetuned-nl2sql"

# Download and save the model and tokenizer
model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
tokenizer = AutoTokenizer.from_pretrained(model_name)

model.save_pretrained("./local_t5_nl2sql")
tokenizer.save_pretrained("./local_t5_nl2sql")
