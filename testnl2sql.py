from transformers import AutoModelForCausalLM, AutoTokenizer
import torch

def main():
    local_dir = "./local_bart_nl2sql"
    model = AutoModelForCausalLM.from_pretrained(local_dir)
    tokenizer = AutoTokenizer.from_pretrained(local_dir)

    print("Enter your question in English (or type 'exit' to quit):")
    while True:
        question = input("\nQuestion: ")
        if question.strip().lower() == "exit":
            break

        # If you're using a model fine-tuned for NL2SQL, adjust the prompt style as needed!
        prompt = f"{question.strip()}"

        inputs = tokenizer(prompt, return_tensors="pt")
        with torch.no_grad():
            output_ids = model.generate(
                **inputs,
                max_length=128,
                num_beams=5,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id if tokenizer.eos_token_id is not None else tokenizer.pad_token_id
            )
        output_text = tokenizer.decode(output_ids[0], skip_special_tokens=True)

        print("\nGenerated SQL Query:")
        print(output_text)
        print("-" * 40)

if __name__ == "__main__":
    main()
