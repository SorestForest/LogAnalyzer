import analyzer
import retriever

ADMIN_NAME = "Powell"
ADMIN_FRACTION = "FIB"

def adminFormatter():
    while True:
        id, time, punish = input('Введите айди и наказание: ').split(' ')
        if id == punish == '0':
            break
        print(f'prison {id} {time} {punish}')
        print(f'warn {id}')


if __name__ == '__main__':
    while True:
        print('Admin Scripts // by Powell')
        print(f'Logged as {ADMIN_NAME} {ADMIN_FRACTION}')
        print('0 - Выйти')
        print('1 - Log Analyzer')
        print('2 - Faction Changer')
        print('3 - Log Retriever')
        choice = input("Ваш выбор (1/2/3): ").strip()
        if choice == '1':
            analyzer.log_checker()
        elif choice == '0':
            print('Завершение работы скриптов.')
            break
        elif choice == '2':
            ADMIN_FRACTION = input("Впишите название фракции: ")
        elif choice == '3':
            retriever.log_retriever()
