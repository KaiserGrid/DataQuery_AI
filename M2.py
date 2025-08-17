from transformers import AutoModelForCausalLM, AutoTokenizer

model = AutoModelForCausalLM.from_pretrained("google-t5/t5-small")
tokenizer = AutoTokenizer.from_pretrained("google-t5/t5-small")

model.save_pretrained("./local_googlet5_nl2sql")
tokenizer.save_pretrained("./local_googlet5_nl2sql")
