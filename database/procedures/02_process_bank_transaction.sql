
SET SQLBLANKLINES ON;

CREATE OR REPLACE PROCEDURE PROCESS_BANK_TRANSACTION (
    p_transaction_type       IN VARCHAR2,
    p_transaction_amount     IN NUMBER,
    p_transaction_channel    IN VARCHAR2,
    p_transaction_location   IN VARCHAR2,

    p_transaction_id         OUT NUMBER,
    p_transaction_reference  OUT VARCHAR2,

    p_source_account_id      IN NUMBER DEFAULT NULL,
    p_destination_account_id IN NUMBER DEFAULT NULL,
    p_merchant_id            IN NUMBER DEFAULT NULL,

    p_device_id              IN NUMBER DEFAULT NULL,
    p_atm_terminal_id        IN NUMBER DEFAULT NULL,
    p_pos_terminal_id        IN NUMBER DEFAULT NULL,
    p_branch_id              IN NUMBER DEFAULT NULL,

    p_ip_address             IN VARCHAR2 DEFAULT NULL,
    p_created_by             IN NUMBER DEFAULT NULL,
    p_transaction_description IN VARCHAR2 DEFAULT NULL,

    p_transaction_timestamp  IN TIMESTAMP WITH TIME ZONE DEFAULT NULL
)
AS
    v_source_balance       NUMBER(15,2);
    v_destination_balance  NUMBER(15,2);

    v_source_after         NUMBER(15,2);
    v_destination_after    NUMBER(15,2);

    v_source_status        VARCHAR2(15);
    v_destination_status   VARCHAR2(15);

    v_transaction_timestamp TIMESTAMP WITH TIME ZONE;

    -- Daily transaction limit variables
    v_daily_account_id       ACCOUNTS.ACCOUNT_ID%TYPE;
    v_per_transaction_limit  NUMBER(15,2);
    v_daily_limit            NUMBER(15,2);
    v_daily_total            NUMBER(15,2);

    v_day_start              TIMESTAMP WITH TIME ZONE;
    v_day_end                TIMESTAMP WITH TIME ZONE;

    v_local_timestamp        TIMESTAMP;
    -- Error handling variables
v_error_code             NUMBER;
v_error_message          VARCHAR2(1000);

BEGIN
    SAVEPOINT sp_process_bank_txn;

    ------------------------------------------------
    -- 1. BASIC VALIDATION
    ------------------------------------------------

    IF p_transaction_type IS NULL
       OR p_transaction_type NOT IN (
           'FUND_TRANSFER',
           'DEPOSIT',
           'WITHDRAWAL',
           'CARD_PAYMENT',
           'BILL_PAYMENT'
       )
    THEN
        RAISE_APPLICATION_ERROR(-20030,
            'Invalid transaction type.');
    END IF;

    IF p_transaction_amount IS NULL
       OR p_transaction_amount <= 0
    THEN
        RAISE_APPLICATION_ERROR(-20031,
            'Transaction amount must be greater than zero.');
    END IF;

    IF p_transaction_channel IS NULL
       OR p_transaction_channel NOT IN (
           'ATM',
           'POS_TERMINAL',
           'BANK_BRANCH',
           'MOBILE_BANKING',
           'INTERNET_BANKING'
       )
    THEN
        RAISE_APPLICATION_ERROR(-20032,
            'Invalid transaction channel.');
    END IF;

    IF p_transaction_location IS NULL THEN
        RAISE_APPLICATION_ERROR(-20033,
            'Transaction location is required.');
    END IF;

    ------------------------------------------------
    -- 2. TRANSACTION TYPE / ACCOUNT VALIDATION
    ------------------------------------------------

    IF p_transaction_type = 'FUND_TRANSFER' THEN

        IF p_source_account_id IS NULL
           OR p_destination_account_id IS NULL
           OR p_source_account_id = p_destination_account_id
           OR p_merchant_id IS NOT NULL
        THEN
            RAISE_APPLICATION_ERROR(-20034,
                'Invalid fund transfer account configuration.');
        END IF;

    ELSIF p_transaction_type = 'DEPOSIT' THEN

        IF p_source_account_id IS NOT NULL
           OR p_destination_account_id IS NULL
           OR p_merchant_id IS NOT NULL
        THEN
            RAISE_APPLICATION_ERROR(-20035,
                'Invalid deposit account configuration.');
        END IF;

    ELSIF p_transaction_type = 'WITHDRAWAL' THEN

        IF p_source_account_id IS NULL
           OR p_destination_account_id IS NOT NULL
           OR p_merchant_id IS NOT NULL
        THEN
            RAISE_APPLICATION_ERROR(-20036,
                'Invalid withdrawal account configuration.');
        END IF;

    ELSE

        IF p_source_account_id IS NULL
           OR p_destination_account_id IS NOT NULL
           OR p_merchant_id IS NULL
        THEN
            RAISE_APPLICATION_ERROR(-20037,
                'Invalid payment account configuration.');
        END IF;

    END IF;

    ------------------------------------------------
    -- 3. CHANNEL / TRANSACTION TYPE VALIDATION
    ------------------------------------------------

    IF p_transaction_channel = 'ATM'
       AND p_transaction_type <> 'WITHDRAWAL'
    THEN
        RAISE_APPLICATION_ERROR(-20038,
            'ATM supports withdrawal only.');

    ELSIF p_transaction_channel = 'POS_TERMINAL'
       AND p_transaction_type <> 'CARD_PAYMENT'
    THEN
        RAISE_APPLICATION_ERROR(-20039,
            'POS supports card payment only.');

    ELSIF p_transaction_channel = 'BANK_BRANCH'
       AND p_transaction_type NOT IN ('DEPOSIT', 'WITHDRAWAL')
    THEN
        RAISE_APPLICATION_ERROR(-20040,
            'Bank branch supports deposit and withdrawal only.');

    ELSIF p_transaction_channel IN (
        'MOBILE_BANKING',
        'INTERNET_BANKING'
    )
       AND p_transaction_type NOT IN (
           'FUND_TRANSFER',
           'BILL_PAYMENT'
       )
    THEN
        RAISE_APPLICATION_ERROR(-20041,
            'Mobile and Internet Banking support fund transfer and bill payment only.');

    END IF;

    ------------------------------------------------
    -- 4. CHANNEL / TERMINAL VALIDATION
    ------------------------------------------------

    IF p_transaction_channel = 'ATM' THEN

        IF p_atm_terminal_id IS NULL
           OR p_pos_terminal_id IS NOT NULL
           OR p_device_id IS NOT NULL
           OR p_branch_id IS NOT NULL
        THEN
            RAISE_APPLICATION_ERROR(-20042,
                'Invalid ATM terminal configuration.');
        END IF;

    ELSIF p_transaction_channel = 'POS_TERMINAL' THEN

        IF p_pos_terminal_id IS NULL
           OR p_atm_terminal_id IS NOT NULL
           OR p_device_id IS NOT NULL
           OR p_branch_id IS NOT NULL
        THEN
            RAISE_APPLICATION_ERROR(-20043,
                'Invalid POS terminal configuration.');
        END IF;

    ELSIF p_transaction_channel = 'BANK_BRANCH' THEN

        IF p_branch_id IS NULL
           OR p_atm_terminal_id IS NOT NULL
           OR p_pos_terminal_id IS NOT NULL
           OR p_device_id IS NOT NULL
        THEN
            RAISE_APPLICATION_ERROR(-20044,
                'Invalid bank branch configuration.');
        END IF;

    ELSE

        IF p_device_id IS NULL
           OR p_atm_terminal_id IS NOT NULL
           OR p_pos_terminal_id IS NOT NULL
           OR p_branch_id IS NOT NULL
        THEN
            RAISE_APPLICATION_ERROR(-20045,
                'Invalid mobile/internet banking device configuration.');
        END IF;

    END IF;

    ------------------------------------------------
    -- 5. TRANSACTION TIMESTAMP
    ------------------------------------------------

    IF p_transaction_timestamp IS NULL THEN

        v_transaction_timestamp :=
            SYSTIMESTAMP AT TIME ZONE '+06:00';

    ELSE

        v_transaction_timestamp :=
            p_transaction_timestamp;

    END IF;

    ------------------------------------------------
    -- 6. LOCK ACCOUNTS AND CHECK BALANCES
    ------------------------------------------------

    IF p_transaction_type = 'FUND_TRANSFER' THEN

        -- Lock accounts in ascending ID order
        -- to reduce deadlock risk.

        IF p_source_account_id < p_destination_account_id THEN

            SELECT ACCOUNT_STATUS, BALANCE
            INTO v_source_status, v_source_balance
            FROM ACCOUNTS
            WHERE ACCOUNT_ID = p_source_account_id
            FOR UPDATE;

            SELECT ACCOUNT_STATUS, BALANCE
            INTO v_destination_status, v_destination_balance
            FROM ACCOUNTS
            WHERE ACCOUNT_ID = p_destination_account_id
            FOR UPDATE;

        ELSE

            SELECT ACCOUNT_STATUS, BALANCE
            INTO v_destination_status, v_destination_balance
            FROM ACCOUNTS
            WHERE ACCOUNT_ID = p_destination_account_id
            FOR UPDATE;

            SELECT ACCOUNT_STATUS, BALANCE
            INTO v_source_status, v_source_balance
            FROM ACCOUNTS
            WHERE ACCOUNT_ID = p_source_account_id
            FOR UPDATE;

        END IF;

        IF v_source_status <> 'ACTIVE'
           OR v_destination_status <> 'ACTIVE'
        THEN
            RAISE_APPLICATION_ERROR(-20046,
                'Both transfer accounts must be active.');
        END IF;

        IF v_source_balance < p_transaction_amount THEN
            RAISE_APPLICATION_ERROR(-20047,
                'Insufficient source account balance.');
        END IF;

        v_source_after :=
            v_source_balance - p_transaction_amount;

        v_destination_after :=
            v_destination_balance + p_transaction_amount;

    ELSIF p_transaction_type = 'DEPOSIT' THEN

        SELECT ACCOUNT_STATUS, BALANCE
        INTO v_destination_status, v_destination_balance
        FROM ACCOUNTS
        WHERE ACCOUNT_ID = p_destination_account_id
        FOR UPDATE;

        IF v_destination_status <> 'ACTIVE' THEN
            RAISE_APPLICATION_ERROR(-20048,
                'Destination account is not active.');
        END IF;

        v_destination_after :=
            v_destination_balance + p_transaction_amount;

    ELSE

        SELECT ACCOUNT_STATUS, BALANCE
        INTO v_source_status, v_source_balance
        FROM ACCOUNTS
        WHERE ACCOUNT_ID = p_source_account_id
        FOR UPDATE;

        IF v_source_status <> 'ACTIVE' THEN
            RAISE_APPLICATION_ERROR(-20049,
                'Source account is not active.');
        END IF;

        IF v_source_balance < p_transaction_amount THEN
            RAISE_APPLICATION_ERROR(-20050,
                'Insufficient source account balance.');
        END IF;

        v_source_after :=
            v_source_balance - p_transaction_amount;

    END IF;

    ------------------------------------------------
    -- 7. DAILY TRANSACTION LIMIT VALIDATION
    ------------------------------------------------

    -- Set per-transaction and daily limits

    CASE p_transaction_type

        WHEN 'FUND_TRANSFER' THEN
            v_per_transaction_limit := 500000;
            v_daily_limit := 1000000;

        WHEN 'DEPOSIT' THEN
            v_per_transaction_limit := 500000;
            v_daily_limit := 1000000;

        WHEN 'WITHDRAWAL' THEN
            v_per_transaction_limit := 100000;
            v_daily_limit := 200000;

        WHEN 'CARD_PAYMENT' THEN
            v_per_transaction_limit := 200000;
            v_daily_limit := 300000;

        WHEN 'BILL_PAYMENT' THEN
            v_per_transaction_limit := 100000;
            v_daily_limit := 200000;

    END CASE;

    -- Validate individual transaction amount

    IF p_transaction_amount > v_per_transaction_limit THEN

        RAISE_APPLICATION_ERROR(-20016,
            'Transaction amount exceeds the per-transaction limit.');

    END IF;

    -- Determine account used for daily limit calculation

    IF p_transaction_type = 'DEPOSIT' THEN

        v_daily_account_id := p_destination_account_id;

    ELSE

        v_daily_account_id := p_source_account_id;

    END IF;

    -- Convert transaction timestamp to Bangladesh time

    v_local_timestamp :=
        CAST(
            v_transaction_timestamp AT TIME ZONE '+06:00'
            AS TIMESTAMP
        );

    -- Calculate Bangladesh local day boundaries

    v_day_start :=
        FROM_TZ(
            CAST(TRUNC(v_local_timestamp) AS TIMESTAMP),
            '+06:00'
        );

    v_day_end :=
        v_day_start + INTERVAL '1' DAY;

    -- Calculate today's successful transaction total

    IF p_transaction_type = 'DEPOSIT' THEN

        SELECT NVL(SUM(TRANSACTION_AMOUNT), 0)
        INTO v_daily_total
        FROM TRANSACTIONS
        WHERE TRANSACTION_TYPE = p_transaction_type
          AND DESTINATION_ACCOUNT_ID = v_daily_account_id
          AND TRANSACTION_STATUS = 'SUCCESS'
          AND TRANSACTION_TIMESTAMP >= v_day_start
          AND TRANSACTION_TIMESTAMP < v_day_end;

    ELSE

        SELECT NVL(SUM(TRANSACTION_AMOUNT), 0)
        INTO v_daily_total
        FROM TRANSACTIONS
        WHERE TRANSACTION_TYPE = p_transaction_type
          AND SOURCE_ACCOUNT_ID = v_daily_account_id
          AND TRANSACTION_STATUS = 'SUCCESS'
          AND TRANSACTION_TIMESTAMP >= v_day_start
          AND TRANSACTION_TIMESTAMP < v_day_end;

    END IF;

    -- Include current transaction in daily total

    IF v_daily_total + p_transaction_amount > v_daily_limit THEN

        RAISE_APPLICATION_ERROR(-20017,
            'Daily transaction limit exceeded.');

    END IF;

    ------------------------------------------------
    -- 8. UPDATE ACCOUNT BALANCES
    ------------------------------------------------

    IF p_transaction_type = 'FUND_TRANSFER' THEN

        UPDATE ACCOUNTS
        SET BALANCE = v_source_after
        WHERE ACCOUNT_ID = p_source_account_id;

        UPDATE ACCOUNTS
        SET BALANCE = v_destination_after
        WHERE ACCOUNT_ID = p_destination_account_id;

    ELSIF p_transaction_type = 'DEPOSIT' THEN

        UPDATE ACCOUNTS
        SET BALANCE = v_destination_after
        WHERE ACCOUNT_ID = p_destination_account_id;

    ELSE

        UPDATE ACCOUNTS
        SET BALANCE = v_source_after
        WHERE ACCOUNT_ID = p_source_account_id;

    END IF;

    ------------------------------------------------
    -- 9. INSERT TRANSACTION RECORD
    ------------------------------------------------

    INSERT INTO TRANSACTIONS (
        TRANSACTION_TYPE,
        TRANSACTION_AMOUNT,
        CURRENCY,
        TRANSACTION_TIMESTAMP,

        SOURCE_ACCOUNT_ID,
        DESTINATION_ACCOUNT_ID,
        MERCHANT_ID,

        TRANSACTION_CHANNEL,
        TRANSACTION_LOCATION,

        IP_ADDRESS,
        DEVICE_ID,
        ATM_TERMINAL_ID,
        POS_TERMINAL_ID,
        BRANCH_ID,

        SOURCE_BALANCE_BEFORE,
        SOURCE_BALANCE_AFTER,

        DESTINATION_BALANCE_BEFORE,
        DESTINATION_BALANCE_AFTER,

        CREATED_BY,
        TRANSACTION_DESCRIPTION
    )
    VALUES (
        p_transaction_type,
        p_transaction_amount,
        'BDT',
        v_transaction_timestamp,

        p_source_account_id,
        p_destination_account_id,
        p_merchant_id,

        p_transaction_channel,
        p_transaction_location,

        p_ip_address,
        p_device_id,
        p_atm_terminal_id,
        p_pos_terminal_id,
        p_branch_id,

        v_source_balance,
        v_source_after,

        v_destination_balance,
        v_destination_after,

        p_created_by,
        p_transaction_description
    )
    RETURNING
        TRANSACTION_ID,
        TRANSACTION_REFERENCE
    INTO
        p_transaction_id,
        p_transaction_reference;


EXCEPTION
    WHEN OTHERS THEN

        -- Preserve original error information
        v_error_code := SQLCODE;
        v_error_message := SQLERRM;

        -- Rollback the failed transaction
        ROLLBACK TO sp_process_bank_txn;

        -- Log only transaction limit violations
        IF v_error_code IN (-20016, -20017) THEN

            BEGIN
                LOG_TRANSACTION_REJECTION(
                    P_USER_ID    => P_CREATED_BY,
                    P_ENTITY_ID  => NULL,
                    P_IP_ADDRESS => P_IP_ADDRESS,
                    P_DETAILS    => SUBSTR(
                        'Transaction Type: ' || P_TRANSACTION_TYPE ||
                        '; Amount: BDT ' || P_TRANSACTION_AMOUNT ||
                        '; Error Code: ' || v_error_code ||
                        '; Error: ' || v_error_message,
                        1,
                        1000
                    )
                );

            EXCEPTION
                WHEN OTHERS THEN
                    NULL;
            END;

        END IF;

        -- Re-raise the original transaction error
        RAISE;

END PROCESS_BANK_TRANSACTION;
/


END PROCESS_BANK_TRANSACTION;
/

SHOW ERRORS PROCEDURE PROCESS_BANK_TRANSACTION;
