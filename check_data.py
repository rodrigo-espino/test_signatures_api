import csv
from collections import defaultdict

def check_data():
    input_file = 'credenciales_output.csv'
    
    players = defaultdict(set)
    
    try:
        with open(input_file, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row['tipo_credencial'] == 'CREDENCIAL_ELECTOR':
                    pid = row['id_jugador']
                    side = row['lado']
                    players[pid].add(side)
        
        valid_players = []
        for pid, sides in players.items():
            if 'Front' in sides and 'Back' in sides:
                valid_players.append(pid)
                
        print(f"Total valid players (with both Front and Back): {len(valid_players)}")
        
        if len(valid_players) >= 1000:
            print("Sufficient players found for 5 batches of 200 players each.")
        else:
            print(f"WARNING: Not enough valid players. Need 1000, found {len(valid_players)}.")
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_data()
